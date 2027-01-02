"""What a coach's page (and the chat) shows: this week, the next one, the verdicts and what was shortened."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from janus import models
from janus.coaches import definitions as coach_definitions
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import rules as coach_rules
from janus.coaches import service as coach_service
from janus.coaches import sheet as coach_sheet
from janus.coaches import watch as coach_watch
from janus.coaches.changes import checkins
from janus.coaches.plan import PlanWeek
from janus.coaches.service import SHEET, naive
from janus.coaches.watch import DayRun
from janus.schemas import coaches as schemas
from janus.services import drive_service, oauth_connection_service, watch_service

RECENT_REVIEWS = 8
RECENT_CHANGES = 20


def _watch_day(row: models.CoachCheckin | None, run: DayRun | None) -> schemas.WatchDay | None:
    """What the watch recorded, unless the owner has said otherwise since."""
    if row is None or run is None or row.watch_amount is None:
        return None
    return schemas.WatchDay(minutes=run.minutes, km=run.km, pulse=run.pulse, time=f"{run.started_at:%H:%M}")


def _day(
    day: date, planned: float | None, text: str | None, row: models.CoachCheckin | None, run: DayRun | None
) -> schemas.CoachDay:
    answered = row is not None and (row.status == coach_rhythm.ANSWERED or row.actual is not None)
    return schemas.CoachDay(
        day=day,
        planned=planned,
        text=text,
        result=row.result if answered else None,
        actual=row.actual if answered else None,
        effort=row.effort if answered else None,
        complaints=bool(answered and row.complaints),
        watch=_watch_day(row, run),
    )


def _week(
    db: Session, coach: models.Coach, week: PlanWeek | None, changes: list[models.CoachChange]
) -> schemas.CoachWeek | None:
    if week is None:
        return None
    rows = checkins(db, coach, week.start, week.end)
    runs = coach_watch.runs(db, coach, week.start, week.end)
    if coach.source == SHEET:
        units = {unit.day: unit for unit in week.units if unit.target or unit.text}
        reported = {day for day, row in rows.items() if row.actual is not None}
        days = [
            _day(
                day,
                units[day].target if day in units else None,
                units[day].text if day in units else None,
                rows.get(day),
                runs.get(day),
            )
            for day in sorted({*units, *reported})
        ]
        before = {change.day: coach_sheet.unpack(change.old_value) for change in reversed(changes)}
        for entry in days:
            entry.planned_before = before.get(entry.day)
    else:
        days = [
            _day(day, row.planned, None, row, runs.get(day))
            for day, row in sorted(rows.items())
            if row.actual is not None
        ]
    return schemas.CoachWeek(
        start=week.start,
        end=week.end,
        phase=week.phase,
        note=week.note,
        days=days,
        planned=sum(unit.target or 0 for unit in week.units),
        actual=sum(day.actual or 0 for day in days),
        units_planned=sum(bool(unit.target) for unit in week.units),
        units_done=sum(bool(day.actual) for day in days),
    )


def _change(change: models.CoachChange, today: date) -> schemas.CoachChangeInfo:
    last_day = change.day or change.week_start + timedelta(days=6)
    return schemas.CoachChangeInfo(
        id=change.id,
        week_start=change.week_start,
        day=change.day,
        old=coach_sheet.unpack(change.old_value),
        new=coach_sheet.unpack(change.new_value),
        status=change.status,
        can_undo=change.status == coach_service.APPLIED and last_day >= today,
    )


def _question(db: Session, coach: models.Coach, now: datetime | None) -> schemas.CoachQuestion | None:
    row = coach_rhythm.open_question(db, coach, now) if coach.status == coach_service.ACTIVE else None
    if row is None:
        return None
    week = coach_service.week_of(db, coach, row.day) if row.kind == coach_rhythm.WEEK else None
    return schemas.CoachQuestion(
        id=row.id,
        day=row.day,
        kind=row.kind,
        planned=row.planned,
        watch=_watch_day(row, coach_watch.runs(db, coach, row.day, row.day).get(row.day)),
        sleep=_sleep(db, coach, week),
    )


def _sleep(db: Session, coach: models.Coach, week: PlanWeek | None) -> schemas.WatchSleep | None:
    found = coach_watch.sleep(db, coach, week) if week else None
    return schemas.WatchSleep.model_validate(found) if found else None


def _watch(db: Session, coach: models.Coach, today: date) -> schemas.CoachWatch | None:
    if not coach_watch.can_use(db, coach):
        return None
    connection = watch_service.connection_of(db, coach.user_id)
    if not coach.watch_sports:
        # Only a training plan is asked at once; any other coach finds the watch in its settings.
        is_offer = coach.watch_sports is None and coach.source == SHEET
        return schemas.CoachWatch(state="offer" if is_offer else "off", connected=connection is not None, sports=[])
    recorded = coach_watch.runs(db, coach, today - timedelta(days=30), today)
    return schemas.CoachWatch(
        state="on",
        connected=connection is not None,
        sports=coach.watch_sports,
        last_run_day=max(recorded) if recorded else None,
        last_run_time=f"{recorded[max(recorded)].started_at:%H:%M}" if recorded else None,
        sync_error=connection.sync_error if connection else None,
        sleep=_sleep(db, coach, coach_service.week_of(db, coach, today)),
    )


def get_info(db: Session, coach: models.Coach, now: datetime | None = None) -> schemas.CoachInfo:
    """One coach, from what is stored: this never calls Google."""
    today = coach_service.local_now(coach, naive(now)).date()
    changes = (
        db.query(models.CoachChange)
        .filter(models.CoachChange.coach_id == coach.id, models.CoachChange.kind == "target")
        .order_by(models.CoachChange.id.desc())
        .limit(RECENT_CHANGES)
        .all()
    )
    standing = [change for change in changes if change.status == coach_service.APPLIED]
    reviews = (
        db.query(models.CoachReview)
        .filter(models.CoachReview.coach_id == coach.id)
        .order_by(models.CoachReview.week_start.desc())
        .limit(RECENT_REVIEWS)
        .all()
    )
    week = coach_service.week_of(db, coach, today)
    start = week.start if week else coach_service.monday_of(today)
    columns = coach.sheet_columns or {}
    definition = coach_definitions.of(coach)
    return schemas.CoachInfo(
        id=coach.id,
        name=coach.name,
        definition=schemas.CoachKind(
            kind=definition.kind,
            label=definition.label,
            asks_effort=definition.asks_effort,
            asks_complaints=definition.asks_complaints,
            asks_sleep=coach_definitions.SLEEP in definition.week_asks,
            asks_stress=coach_definitions.STRESS in definition.week_asks,
            can_shorten=definition.can_shorten,
        ),
        goal=coach.goal,
        goal_date=coach.goal_date,
        status=coach.status,
        source=coach.source,
        unit=coach.unit,
        weekly_units=coach.weekly_units,
        unit_amount=coach.unit_amount,
        sheet_title=coach.sheet_title,
        sheet_tab=coach.sheet_tab,
        sheet_url=f"https://docs.google.com/spreadsheets/d/{coach.sheet_id}" if coach.sheet_id else None,
        writes_reports=bool(columns.get("actual") or columns.get("feedback")),
        timezone=coach.timezone,
        ask_at=coach.ask_at,
        may_shorten=coach.may_shorten,
        rules=schemas.CoachRules(**coach_rules.rules_of(coach.rules, definition.default_rules)),
        on_hold_since=coach.on_hold_since,
        synced_at=coach.synced_at,
        sync_error=coach.sync_error,
        today=today,
        question=_question(db, coach, now),
        can_report_today=not any(review.week_start == start for review in reviews),
        week=_week(db, coach, week, standing),
        next_week=_week(db, coach, coach_service.week_of(db, coach, start + timedelta(days=7)), standing),
        reviews=[schemas.CoachReviewInfo.model_validate(review) for review in reviews],
        changes=[_change(change, today) for change in changes],
        watch=_watch(db, coach, today),
    )


def for_model(info: schemas.CoachInfo) -> dict[str, Any]:
    """A coach as a model may see it: without pulse, sleep, distance and times from the watch.

    The amounts of the days stay, as they are what the owner would have reported.
    """
    days = {"days": {"__all__": {"watch"}}}
    hidden: dict[str, Any] = {"watch": True, "question": {"watch", "sleep"}, "week": days, "next_week": days}
    hidden["definition"] = True  # What the page shows or hides is nothing a model needs.
    return info.model_dump(mode="json", exclude_none=True, exclude=hidden)


def get_overview(db: Session, user_id: int, now: datetime | None = None) -> schemas.CoachOverview:
    """All of the owner's coaches."""
    return schemas.CoachOverview(
        coaches=[get_info(db, coach, now) for coach in coach_service.list_coaches(db, user_id)],
        google_connected=oauth_connection_service.get_connection(db, user_id, oauth_connection_service.GOOGLE)
        is not None,
        drive_allowed=drive_service.is_allowed(db, user_id),
    )
