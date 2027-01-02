"""The rhythm of a coach: one short question on training evenings, and one verdict a week.

:func:`run_due` runs with every poll of the trigger worker. It asks at most one question per coach and day, and
none while the owner is away. Answers are stored as they are and never cost a model call. After the last day of
a week :mod:`janus.coaches.rules` judges it, and a yellow or red week shortens the next one.
With a watch, :mod:`janus.coaches.watch` fills in the amounts first.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from janus import models
from janus.coaches import changes as coach_changes
from janus.coaches import definitions as coach_definitions
from janus.coaches import rules as coach_rules
from janus.coaches import service as coach_service
from janus.coaches import sheet as coach_sheet
from janus.coaches import watch as coach_watch
from janus.coaches.changes import checkins, shorten_next_week, write_reports
from janus.coaches.plan import PlanWeek
from janus.coaches.rules import DayFacts
from janus.coaches.service import ANSWERED, MEASURED, OPEN, UNIT, CoachError, naive, review_of
from janus.coaches.sheet import SheetError
from janus.services import vacation_service, watch_service

logger = logging.getLogger(__name__)

SKIPPED = "skipped"
HOLD = "hold"
WEEK = "week"

#: After this many unanswered questions in a row the coach only asks on the last day of a week.
QUIET_AFTER = 3
#: A plan this old is read again before a question is asked.
PLAN_MAX_AGE = timedelta(minutes=30)
#: A week nobody answered on its last day is judged the next day at noon.
LATE_REVIEW_AT = time(12, 0)


def open_question(db: Session, coach: models.Coach, now: datetime | None = None) -> models.CoachCheckin | None:
    """The question the coach waits on; yesterday's still counts until the next one is due."""
    today = coach_service.local_now(coach, naive(now)).date()
    return (
        db.query(models.CoachCheckin)
        .filter(
            models.CoachCheckin.coach_id == coach.id,
            models.CoachCheckin.status == OPEN,
            models.CoachCheckin.day >= today - timedelta(days=1),
        )
        .order_by(models.CoachCheckin.day.desc())
        .first()
    )


# --- asking ---------------------------------------------------------------------------------------------------


def _is_quiet(db: Session, coach: models.Coach, today: date) -> bool:
    recent = (
        db.query(models.CoachCheckin.status)
        .filter(models.CoachCheckin.coach_id == coach.id, models.CoachCheckin.day < today)
        # Nothing was asked on a day only the watch knows about.
        .filter(models.CoachCheckin.status != MEASURED)
        .order_by(models.CoachCheckin.day.desc())
        .limit(QUIET_AFTER)
        .all()
    )
    return len(recent) == QUIET_AFTER and all(status != ANSWERED for (status,) in recent)


def question_for(db: Session, coach: models.Coach, today: date) -> tuple[str, float | None] | None:
    """What to ask this evening and the amount planned today, or ``None`` for no question."""
    week = coach_service.week_of(db, coach, today)
    if week is None or not any(unit.target for unit in week.units):
        return None
    is_last_day = today == week.end
    if coach.source == coach_service.SHEET:
        unit = week.unit_on(today)
        planned = unit.target if unit else None
    else:
        # Without fixed days there is only something to ask once the units left need every day left.
        done = sum(bool(row.actual) for row in checkins(db, coach, week.start, today).values())
        left = len(week.units) - done
        planned = coach.unit_amount if left > 0 and left >= (week.end - today).days + 1 else None
    if planned is None and not is_last_day:
        return None
    if coach.on_hold_since is not None:
        return HOLD, planned
    if is_last_day:
        return WEEK, planned
    return None if _is_quiet(db, coach, today) else (UNIT, planned)


def _question_after_run(db: Session, coach: models.Coach, row: models.CoachCheckin) -> tuple[str, float | None] | None:
    """What to ask after a run on a day that would otherwise pass without a question."""
    if coach.on_hold_since is not None:
        return HOLD, row.planned
    return None if _is_quiet(db, coach, row.day) else (UNIT, row.planned)


def _refresh(db: Session, coach: models.Coach, now: datetime, max_age: timedelta = PLAN_MAX_AGE) -> None:
    """Read the spreadsheet again if the cached plan is old; without Google the cached plan is used."""
    if coach.source != coach_service.SHEET or (coach.sync_due_at and coach.sync_due_at > now):
        return
    if coach.synced_at is not None and now - coach.synced_at < max_age:
        return
    try:
        coach_sheet.load(db, coach, now)
    except SheetError as error:
        coach_sheet.failed(coach, error, now)
    db.commit()


def _ask(db: Session, coach: models.Coach, now: datetime) -> None:
    local = coach_service.local_now(coach, now)
    today = local.date()
    if f"{local:%H:%M}" < coach.ask_at or vacation_service.is_away(db, coach.user_id, now):
        return
    row = checkins(db, coach, today, today).get(today)
    if row is not None and row.status != MEASURED:
        return
    _refresh(db, coach, now)
    question = question_for(db, coach, today)
    if question is None and row is not None:
        question = _question_after_run(db, coach, row)
    if question is None:
        return
    coach_service.expire_open(db, coach, before=today)
    kind, planned = question
    if row is None:
        row = models.CoachCheckin(coach_id=coach.id, user_id=coach.user_id, day=today, planned=planned)
        db.add(row)
    row.kind = kind
    row.status = OPEN
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # The owner logged this day at the same moment.


# --- answering ------------------------------------------------------------------------------------------------


def _amount(planned: float | None, result: str, actual: float | None) -> float:
    if result == coach_rules.DROPPED:
        return 0.0
    if actual is not None:
        return actual
    if result == coach_rules.AS_PLANNED and planned:
        return planned
    raise CoachError("Say how much it was.")


def _open_day(db: Session, coach: models.Coach, day: date, now: datetime) -> PlanWeek:
    """The week of a day that may still be reported, or a :class:`CoachError`."""
    today = coach_service.local_now(coach, now).date()
    if day > today or day < coach.started_on or day < today - timedelta(days=7):
        raise CoachError("This day cannot be reported.")
    week = coach_service.week_of(db, coach, day) or PlanWeek(coach_service.monday_of(day))
    if review_of(db, coach, week.start) is not None:
        raise CoachError("This week is already closed.")
    return week


def answer(
    db: Session, coach: models.Coach, day: date, values: dict[str, Any], now: datetime | None = None
) -> models.CoachReview | None:
    """Store how a day went, asked or not; the last day of a week also returns the week's verdict.

    ``result`` may be missing when the watch filled in the amount, or when nothing was planned that day (the weekly
    questions alone).
    """
    moment = naive(now)
    week = _open_day(db, coach, day, moment)
    row = checkins(db, coach, day, day).get(day)
    if row is None:
        row = models.CoachCheckin(coach_id=coach.id, user_id=coach.user_id, day=day, kind=UNIT)
        db.add(row)
    unit = week.unit_on(day) if coach.source == coach_service.SHEET else None
    planned = (unit.target if unit else row.planned) if coach.source == coach_service.SHEET else coach.unit_amount
    definition = coach_definitions.of(coach)
    # What this kind of coach does not ask is not taken either, whoever sends it.
    values = {
        **values,
        "effort": values.get("effort") if definition.asks_effort else None,
        "complaints": bool(values.get("complaints")) and definition.asks_complaints,
        **{name: values.get(name) if name in definition.week_asks else None for name in ("sleep", "stress")},
    }
    result = values.get("result")
    is_measured = row.watch_amount is not None
    # A kind with no weekly questions closes its week with an answer that says nothing.
    has_something_to_say = bool(definition.week_asks) or day != week.end
    if (
        result is None
        and not is_measured
        and not (values.get("sleep") or values.get("stress"))
        and has_something_to_say
    ):
        raise CoachError("Say how it went.")
    if result is not None:
        row.actual = _amount(planned, result, values.get("actual"))
        row.planned = planned
        row.result = result
        row.watch_amount = None  # From now on this day is what the owner says.
    if result is not None or is_measured:
        row.effort = values.get("effort")
        row.complaints = bool(values.get("complaints"))
    row.sleep = values.get("sleep") or row.sleep
    row.stress = values.get("stress") or row.stress
    row.status = ANSWERED
    row.answered_at = moment
    if values.get("complaints") and coach.on_hold_since is None:
        coach.on_hold_since = day
    db.commit()
    if day == week.end:
        return close_week(db, coach, week, moment)
    write_reports(db, coach, week, moment)
    return None


def skip(db: Session, coach: models.Coach, row: models.CoachCheckin, now: datetime | None = None) -> None:
    """Close a question without an answer. Skipping is never held against the owner."""
    if row.status != OPEN:
        raise CoachError("This question is no longer open.")
    row.status = SKIPPED
    db.commit()
    week = coach_service.week_of(db, coach, row.day)
    if week is not None and row.day == week.end:
        close_week(db, coach, week, naive(now))


def settle_hold(
    db: Session, coach: models.Coach, *, gone: bool, full_plan: bool = False, now: datetime | None = None
) -> None:
    """The answer to "are the complaints gone?". ``full_plan`` also takes back every shortening still ahead.

    Raises:
        GoogleDriveError: When the full plan cannot be put back; the hold then stays.
    """
    moment = naive(now)
    today = coach_service.local_now(coach, moment).date()
    if gone and full_plan:
        changes = coach_service.target_changes(db, coach, since=today - timedelta(days=6))
        ahead = [change for change in changes if (change.day or change.week_start + timedelta(days=6)) >= today]
        coach_changes.undo(db, coach, ahead, moment)
    row = open_question(db, coach, moment)
    week = None
    if row is not None and row.kind == HOLD:
        row.status = ANSWERED
        row.complaints = not gone
        row.answered_at = moment
        week = coach_service.week_of(db, coach, row.day)
    # "Gone, but keep it short" on the last day still judges the week as held back; "full plan" does not.
    if gone and full_plan:
        coach.on_hold_since = None
    db.commit()
    if week is not None and row.day == week.end:
        close_week(db, coach, week, moment)
    if gone:
        coach.on_hold_since = None
        db.commit()


# --- the weekly verdict ---------------------------------------------------------------------------------------


def day_facts(db: Session, coach: models.Coach, week: PlanWeek) -> tuple[list[DayFacts], models.CoachCheckin | None]:
    """The week's days as the rules read them, and the row that holds the weekly answers."""
    rows = checkins(db, coach, max(week.start, coach.started_on), week.end)
    last = rows.get(week.end)
    reported = {day: row for day, row in rows.items() if row.actual is not None}
    if coach.source == coach_service.SHEET:
        planned = {unit.day: unit.target for unit in week.units if unit.target and unit.day >= coach.started_on}
    else:
        planned = {day: coach.unit_amount for day in reported}
    facts = []
    for day in sorted({*planned, *reported}):
        row = reported.get(day)
        facts.append(
            DayFacts(
                planned.get(day) or 0,
                row.actual if row else None,
                row.effort if row else None,
            )
        )
    if coach.source == coach_service.WEEKLY and week.start >= coach.started_on:
        # Without fixed days a missing unit only counts as missed once the owner has answered for the week.
        missing = 0.0 if last is not None and last.status == ANSWERED else None
        facts += [DayFacts(coach.unit_amount, missing)] * max(0, len(week.units) - len(facts))
    return facts, last


def _measured_sleep(db: Session, coach: models.Coach, week: PlanWeek) -> str | None:
    measured = coach_watch.sleep(db, coach, week)
    return measured.quality if measured else None


def close_week(db: Session, coach: models.Coach, week: PlanWeek, now: datetime) -> models.CoachReview:
    """Judge a week once, and shorten the next one if the verdict says so."""
    existing = review_of(db, coach, week.start)
    if existing is not None:
        return existing
    if coach.source == coach_service.SHEET:
        # Judged by the plan as it is now, not as it was when it was last read.
        _refresh(db, coach, now, max_age=timedelta(0))
        fresh = coach_service.week_of(db, coach, week.start)
        week = fresh if fresh is not None and fresh.start == week.start else week
    write_reports(db, coach, week, now)
    facts, last = day_facts(db, coach, week)
    definition = coach_definitions.of(coach)
    asks = definition.week_asks
    verdict = coach_rules.assess(
        facts,
        on_hold=coach.on_hold_since is not None,
        sleep=((last.sleep if last else None) or _measured_sleep(db, coach, week)) if "sleep" in asks else None,
        stress=(last.stress if last else None) if "stress" in asks else None,
        rules=coach_rules.rules_of(coach.rules, definition.default_rules),
    )
    if not definition.can_shorten:
        verdict = coach_rules.Verdict(verdict.light, verdict.reasons, 0)
    review = models.CoachReview(
        coach_id=coach.id,
        user_id=coach.user_id,
        week_start=week.start,
        light=verdict.light,
        reasons=list(verdict.reasons),
        planned=sum(fact.planned for fact in facts),
        actual=sum(fact.actual or 0 for fact in facts),
        units_planned=sum(fact.planned > 0 for fact in facts),
        units_done=sum(bool(fact.actual) for fact in facts),
        cut_percent=verdict.cut_percent,
        cut_status="none" if not verdict.cut_percent else "pending" if coach.may_shorten else "suggested",
    )
    db.add(review)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # The worker and an answer closed the week at the same moment.
        return review_of(db, coach, week.start) or review
    if review.cut_status == "pending":
        shorten_next_week(db, coach, review, now)
    return review


# --- the worker -----------------------------------------------------------------------------------------------


def catch_up(db: Session, coach: models.Coach, now: datetime) -> None:
    """Try again what Google refused earlier: reading the plan, writing reports, shortening the next week."""
    coach.sync_due_at = None
    try:
        coach_sheet.load(db, coach, now)
    except SheetError as error:
        coach_sheet.failed(coach, error, now)
        db.commit()
        return
    db.commit()
    today = coach_service.local_now(coach, now).date()
    for day in (today - timedelta(days=7), today):
        week = coach_service.week_of(db, coach, day)
        if week is not None and not write_reports(db, coach, week, now):
            return
    pending = db.query(models.CoachReview).filter(
        models.CoachReview.coach_id == coach.id, models.CoachReview.cut_status == "pending"
    )
    for review in pending.all():
        shorten_next_week(db, coach, review, now)


def _close_last_week(db: Session, coach: models.Coach, now: datetime) -> None:
    """Judge the week before this one, if the owner did not answer on its last day."""
    local = coach_service.local_now(coach, now)
    this_week = coach_service.week_of(db, coach, local.date())
    yesterday = (this_week.start if this_week else coach_service.monday_of(local.date())) - timedelta(days=1)
    if yesterday < coach.started_on:
        return
    if local.date() == yesterday + timedelta(days=1) and local.time() < LATE_REVIEW_AT:
        return
    week = coach_service.week_of(db, coach, yesterday)
    if week is None or not week.units or review_of(db, coach, week.start) is not None:
        return
    coach_service.expire_open(db, coach, before=yesterday + timedelta(days=1))
    close_week(db, coach, week, now)


def run_due(db: Session, now: datetime | None = None) -> None:
    """One pass over every active coach; a coach that fails does not stop the others."""
    moment = naive(now)
    watch_service.delete_old(db, moment)
    ids = [row.id for row in db.query(models.Coach.id).filter(models.Coach.status == coach_service.ACTIVE)]
    for coach_id in ids:
        try:
            coach = db.get(models.Coach, coach_id)
            if coach is None:
                continue
            if coach.sync_due_at is not None and coach.sync_due_at <= moment:
                catch_up(db, coach, moment)
            coach_watch.read(db, coach, moment)
            _close_last_week(db, coach, moment)
            _ask(db, coach, moment)
        except Exception:  # noqa: BLE001 - retried on the next poll
            db.rollback()
            logger.exception("Coach %s could not be checked", coach_id)
