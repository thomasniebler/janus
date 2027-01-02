"""Coach files: create, change and delete them, find their weeks, and take back what a coach changed.

What a coach asks and concludes is in :mod:`janus.coaches.rhythm`, its limits in
:mod:`janus.coaches.rules`, the spreadsheet in :mod:`janus.coaches.sheet`. No step calls a model.

See ``docs/docs/tech-spec/coaches.md``.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from janus import models
from janus.coaches import definitions as coach_definitions
from janus.coaches import plan as coach_plan
from janus.coaches import rules as coach_rules
from janus.coaches import sheet as coach_sheet
from janus.coaches.plan import PlanWeek
from janus.time_utils import to_naive_utc, utcnow

MAX_COACHES = 10
SHEET = "sheet"
WEEKLY = "weekly"
ACTIVE = "active"
PAUSED = "paused"
APPLIED = "applied"
UNDONE = "undone"
OVERRULED = "overruled"
#: States of a day (:class:`janus.models.CoachCheckin`), and the ordinary question.
OPEN = "open"
ANSWERED = "answered"
MEASURED = "measured"
UNIT = "unit"

_CLOCK = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


class CoachError(ValueError):
    """A request a coach refuses; the message is shown to the user."""


def naive(now: datetime | None) -> datetime:
    """``now`` in the form the ``DateTime`` columns store."""
    return to_naive_utc(now or utcnow())


def local_now(coach: models.Coach, now: datetime) -> datetime:
    """``now`` (naive UTC) on the coach's clock."""
    return now.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo(coach.timezone))


def _check_clock(timezone: str, ask_at: str) -> None:
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise CoachError(f"Unknown time zone: {timezone}") from error
    if not _CLOCK.fullmatch(ask_at):
        raise CoachError("The time of the question needs the form HH:MM.")


def list_coaches(db: Session, user_id: int) -> list[models.Coach]:
    """The owner's coaches, oldest first."""
    return db.query(models.Coach).filter(models.Coach.user_id == user_id).order_by(models.Coach.id).all()


def get_owned(db: Session, user_id: int, coach_id: int) -> models.Coach | None:
    """One of the owner's coaches, or ``None``."""
    return db.query(models.Coach).filter(models.Coach.id == coach_id, models.Coach.user_id == user_id).first()


def create(db: Session, user_id: int, values: dict[str, Any], now: datetime | None = None) -> models.Coach:
    """Start a coach. A spreadsheet is read once first, so a coach never starts without a plan.

    Raises:
        CoachError: When the settings do not fit together.
        GoogleDriveError: When the spreadsheet cannot be read.
        PlanError: When its columns do not hold a plan.
    """
    moment = naive(now)
    _check_clock(values["timezone"], values["ask_at"])
    if len(list_coaches(db, user_id)) >= MAX_COACHES:
        raise CoachError(f"At most {MAX_COACHES} coaches; delete one first.")
    definition = coach_definitions.DEFINITIONS.get(values.get("kind") or coach_definitions.DEFAULT_KIND)
    if definition is None:
        raise CoachError(f"There is no coach of the kind “{values.get('kind')}”.")
    if values["source"] not in definition.sources:
        raise CoachError(f"A {definition.label.lower()} coach cannot take its plan from there.")
    rules = coach_rules.rules_of(values.get("rules"), definition.default_rules)
    coach = models.Coach(**{**values, "kind": definition.kind, "rules": rules}, user_id=user_id)
    coach.started_on = local_now(coach, moment).date()
    if coach.source == SHEET:
        if not (coach.sheet_id and coach.sheet_tab and coach.sheet_columns):
            raise CoachError("Choose the spreadsheet, its tab and its columns.")
        coach.sheet_columns = coach_plan.check_columns(coach.sheet_columns)
        coach_sheet.load(db, coach, moment)
        coach.weekly_units = coach.unit_amount = None
    elif not coach.weekly_units or not coach.unit_amount:
        raise CoachError("Say how many units a week, and how long one is.")
    db.add(coach)
    db.commit()
    return coach


def update(db: Session, coach: models.Coach, values: dict[str, Any]) -> None:
    """Change settings; the plan source itself stays."""
    _check_clock(values.get("timezone") or coach.timezone, values.get("ask_at") or coach.ask_at)
    if "rules" in values:
        stored = {**(coach.rules or {}), **(values["rules"] or {})}
        values["rules"] = coach_rules.rules_of(stored, coach_definitions.of(coach).default_rules)
    if coach.source == SHEET:
        values = {name: value for name, value in values.items() if name not in ("weekly_units", "unit_amount")}
    for name, value in values.items():
        setattr(coach, name, value)
    if values.get("status") == PAUSED:
        expire_open(db, coach)
    db.commit()


def expire_open(db: Session, coach: models.Coach, before: date | None = None) -> None:
    """Close questions nobody answered (all, or those of days before ``before``); no commit."""
    rows = db.query(models.CoachCheckin).filter(
        models.CoachCheckin.coach_id == coach.id, models.CoachCheckin.status == OPEN
    )
    for row in rows.all():
        if before is None or row.day < before:
            row.status = "expired"


def _delete_rows(db: Session, column: str, value: int) -> None:
    for model in (models.CoachChange, models.CoachReview, models.CoachCheckin):
        db.query(model).filter(getattr(model, column) == value).delete(synchronize_session=False)


def delete(db: Session, coach: models.Coach) -> None:
    """Delete a coach with its history. The spreadsheet stays as it is."""
    _delete_rows(db, "coach_id", coach.id)
    db.delete(coach)
    db.commit()


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete everything coaches stored for a user who is being deleted; no commit."""
    _delete_rows(db, "user_id", user_id)
    db.query(models.Coach).filter(models.Coach.user_id == user_id).delete(synchronize_session=False)


def monday_of(day: date) -> date:
    """The Monday of ``day``'s week."""
    return day - timedelta(days=day.weekday())


def target_changes(db: Session, coach: models.Coach, *, since: date) -> list[models.CoachChange]:
    """Shortened targets that still stand, of weeks starting on ``since`` or later, newest first."""
    return (
        db.query(models.CoachChange)
        .filter(
            models.CoachChange.coach_id == coach.id,
            models.CoachChange.kind == "target",
            models.CoachChange.status == APPLIED,
            models.CoachChange.week_start >= since,
        )
        .order_by(models.CoachChange.id.desc())
        .all()
    )


def review_of(db: Session, coach: models.Coach, week_start: date) -> models.CoachReview | None:
    """The verdict on the week starting on ``week_start``, once there is one."""
    return (
        db.query(models.CoachReview)
        .filter(models.CoachReview.coach_id == coach.id, models.CoachReview.week_start == week_start)
        .first()
    )


def week_of(db: Session, coach: models.Coach, day: date) -> PlanWeek | None:
    """The planned week ``day`` falls into; ``None`` when the spreadsheet has no such week."""
    if coach.source == SHEET:
        return next((week for week in coach_sheet.cached_plan(coach) if week.start <= day <= week.end), None)
    start = monday_of(day)
    change = next((entry for entry in target_changes(db, coach, since=start) if entry.week_start == start), None)
    units = coach_sheet.unpack(change.new_value) if change else coach.weekly_units
    return coach_plan.weekly_plan(start, units, coach.unit_amount)
