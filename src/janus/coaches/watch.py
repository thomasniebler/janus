"""What a coach does with the owner's watch: it fills in the amount of a day, and judges the week's sleep.

The owner's word always wins: a day they reported themselves is never overwritten, and a session they refuse does not
come back. Nothing here is medical; the pulse is only shown.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from janus import models
from janus.coaches import definitions as coach_definitions
from janus.coaches import rules as coach_rules
from janus.coaches import service as coach_service
from janus.coaches.changes import checkins, write_reports
from janus.coaches.plan import PlanWeek
from janus.coaches.service import ANSWERED, MEASURED, SHEET, UNIT, CoachError, naive, review_of
from janus.connectors import polar
from janus.services import watch_service

#: The units a watch can measure.
MINUTES = "min"
KILOMETRES = "km"
#: Below this share of the plan a session counts as shorter than planned.
AS_PLANNED_FROM = 0.9
#: Fewer nights than this say nothing about a week, so the coach asks instead.
MIN_NIGHTS = 4
#: From this average on sleep was good, or medium; below it was bad. By Polar's sleep score, else by minutes.
GOOD_SCORE, MEDIUM_SCORE = 70, 50
GOOD_MINUTES, MEDIUM_MINUTES = 7 * 60, 6 * 60


@dataclass(frozen=True)
class DayRun:
    """What the watch recorded on one day, added up."""

    minutes: int
    km: float | None
    pulse: int | None
    started_at: datetime


@dataclass(frozen=True)
class WeekSleep:
    """A week's average night. ``quality`` is missing with too few nights."""

    nights: int
    minutes: int
    score: int | None
    pulse: int | None
    quality: str | None


def can_use(db: Session, coach: models.Coach) -> bool:
    """Whether this coach could take its amounts from a watch on this server."""
    if coach.unit not in (MINUTES, KILOMETRES) or not coach_definitions.of(coach).watch_sports:
        return False
    return polar.is_configured() or watch_service.connection_of(db, coach.user_id) is not None


# --- runs -----------------------------------------------------------------------------------------------------


def _mean(values: list[int]) -> int | None:
    return round(sum(values) / len(values)) if values else None


def _add_up(sessions: list[models.WatchRun]) -> DayRun:
    metres = sum(session.metres or 0 for session in sessions)
    with_pulse = [session for session in sessions if session.pulse]
    beats = sum(session.pulse * session.seconds for session in with_pulse)
    return DayRun(
        minutes=round(sum(session.seconds for session in sessions) / 60),
        km=round(metres / 1000, 1) or None,
        pulse=round(beats / sum(session.seconds for session in with_pulse)) if with_pulse else None,
        started_at=sessions[0].started_at,
    )


def runs(db: Session, coach: models.Coach, start: date, end: date) -> dict[date, DayRun]:
    """What the watch recorded for this coach from ``start`` to ``end``."""
    if not coach.watch_sports:
        return {}
    found = watch_service.runs(db, coach.user_id, coach.watch_sports, start, end)
    return {day: _add_up(sessions) for day, sessions in found.items()}


def _forget(db: Session, row: models.CoachCheckin) -> None:
    """Take a recorded amount out of a day again, so that the coach asks as if there had been none."""
    row.watch_amount = None
    if row.kind == UNIT and row.status in (MEASURED, ANSWERED):
        db.delete(row)
        return
    row.actual = row.result = row.effort = None


def _fill(
    db: Session, coach: models.Coach, week: PlanWeek, day: date, row: models.CoachCheckin | None, amount: float | None
) -> bool:
    """Bring one day in line with the watch; whether anything a report shows has changed."""
    if not amount:
        if row is None or row.watch_amount is None:
            return False
        _forget(db, row)
        return True
    if row is not None and row.watch_amount == amount:
        return False
    if row is not None and row.watch_amount is None and row.actual is not None:
        return False  # The owner said themselves how much it was.
    if row is None:
        row = models.CoachCheckin(coach_id=coach.id, user_id=coach.user_id, day=day, kind=UNIT, status=MEASURED)
        db.add(row)
    unit = week.unit_on(day) if coach.source == SHEET else None
    row.planned = (unit.target if unit else None) if coach.source == SHEET else coach.unit_amount
    row.actual = row.watch_amount = amount
    is_shorter = bool(row.planned) and amount < row.planned * AS_PLANNED_FROM
    row.result = coach_rules.SHORTER if is_shorter else coach_rules.AS_PLANNED
    return True


def fill_in(db: Session, coach: models.Coach, now: datetime) -> None:
    """Write what the watch recorded into the days that can still be reported, and into the spreadsheet."""
    if not coach.watch_sports:
        return
    today = coach_service.local_now(coach, now).date()
    start = max(coach.started_on, today - timedelta(days=7))
    recorded = runs(db, coach, start, today)
    rows = checkins(db, coach, start, today)
    changed: dict[date, PlanWeek] = {}
    for day in sorted({*recorded, *rows}):
        week = coach_service.week_of(db, coach, day) or PlanWeek(coach_service.monday_of(day))
        if review_of(db, coach, week.start) is not None:
            continue
        run = recorded.get(day)
        amount = None if run is None else run.km if coach.unit == KILOMETRES else float(run.minutes)
        if _fill(db, coach, week, day, rows.get(day), amount):
            changed[week.start] = week
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # The owner reported this day at the same moment; the next poll looks again.
        return
    for week in changed.values():
        write_reports(db, coach, week, now)


def refuse(db: Session, coach: models.Coach, day: date, now: datetime | None = None) -> None:
    """Say "wrong run": what the watch recorded that day does not count, now or later."""
    moment = naive(now)
    week = coach_service.week_of(db, coach, day) or PlanWeek(coach_service.monday_of(day))
    if review_of(db, coach, week.start) is not None:
        raise CoachError("This week is already closed.")
    found = watch_service.runs(db, coach.user_id, coach.watch_sports or [], day, day).get(day)
    if not found:
        raise CoachError("There is no recorded run on this day.")
    for session in found:
        session.is_refused = True
    db.commit()
    fill_in(db, coach, moment)


# --- sleep ----------------------------------------------------------------------------------------------------


def _quality(scores: list[int], minutes: int) -> str:
    value, good, medium = (
        (sum(scores) / len(scores), GOOD_SCORE, MEDIUM_SCORE)
        if len(scores) >= MIN_NIGHTS
        else (minutes, GOOD_MINUTES, MEDIUM_MINUTES)
    )
    return "good" if value >= good else "medium" if value >= medium else "bad"


def sleep(db: Session, coach: models.Coach, week: PlanWeek) -> WeekSleep | None:
    """The average night of a week, or ``None`` when the watch recorded none."""
    if not coach.watch_sports:
        return None
    found = watch_service.nights(db, coach.user_id, week.start, week.end)
    if not found:
        return None
    minutes = round(sum(night.minutes for night in found) / len(found))
    scores = [night.score for night in found if night.score]
    return WeekSleep(
        nights=len(found),
        minutes=minutes,
        score=_mean(scores),
        pulse=_mean([night.pulse for night in found if night.pulse]),
        quality=_quality(scores, minutes) if len(found) >= MIN_NIGHTS else None,
    )


# --- connect and read -----------------------------------------------------------------------------------------


def _others(db: Session, coach: models.Coach) -> bool:
    return any(other.watch_sports for other in coach_service.list_coaches(db, coach.user_id) if other.id != coach.id)


def use(db: Session, coach: models.Coach, sports: list[str], now: datetime | None = None) -> None:
    """Choose the sports that count. None at all stops using the watch; with the last coach, it is disconnected."""
    if not sports:
        _stop(db, coach)
        return
    allowed = coach_definitions.of(coach).watch_sports
    if not allowed:
        raise CoachError("This kind of coach takes nothing from a watch.")
    if coach.unit not in (MINUTES, KILOMETRES):
        raise CoachError("A watch can only fill in minutes or kilometres.")
    if watch_service.connection_of(db, coach.user_id) is None:
        raise CoachError("Connect Polar first.")
    coach.watch_sports = [sport for sport in watch_service.SPORTS if sport in sports and sport in allowed]
    db.commit()
    fill_in(db, coach, naive(now))


def _stop(db: Session, coach: models.Coach) -> None:
    """Stop using the watch. The amounts filled in so far stay, as if the owner had reported them."""
    coach.watch_sports = []
    rows = db.query(models.CoachCheckin).filter(models.CoachCheckin.coach_id == coach.id)
    rows.filter(models.CoachCheckin.status == MEASURED).update({"status": ANSWERED}, synchronize_session=False)
    rows.filter(models.CoachCheckin.watch_amount.isnot(None)).update({"watch_amount": None}, synchronize_session=False)
    db.commit()
    if not _others(db, coach):
        watch_service.disconnect(db, coach.user_id)


def read(db: Session, coach: models.Coach, now: datetime, *, force: bool = False) -> None:
    """Read the owner's watch if that is due, then fill in this coach's days."""
    if not coach.watch_sports:
        return
    connection = watch_service.connection_of(db, coach.user_id)
    if connection is not None and (force or connection.sync_due_at is None or connection.sync_due_at <= now):
        watch_service.sync(db, connection, now)
    fill_in(db, coach, now)
