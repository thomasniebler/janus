"""Everything a coach writes: what was reported, a shorter next week, and the way back.

Every value is stored with the one before it (:class:`janus.models.CoachChange`). In a spreadsheet a cell is only
written while it still holds what the coach last saw there, so a change by the owner always wins.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from janus import models
from janus.coaches import plan as coach_plan
from janus.coaches import rules as coach_rules
from janus.coaches import service as coach_service
from janus.coaches import sheet as coach_sheet
from janus.coaches.plan import PlanWeek
from janus.coaches.service import APPLIED, OVERRULED, SHEET, UNDONE, naive
from janus.coaches.sheet import CellWrite, SheetError, pack, same_value, unpack


def checkins(db: Session, coach: models.Coach, start: date, end: date) -> dict[date, models.CoachCheckin]:
    """The coach's days from ``start`` to ``end``, both included."""
    rows = db.query(models.CoachCheckin).filter(
        models.CoachCheckin.coach_id == coach.id, models.CoachCheckin.day >= start, models.CoachCheckin.day <= end
    )
    return {row.day: row for row in rows}


def _describe(row: models.CoachCheckin, label: str) -> str:
    words = [f"{label} {row.actual:g}" + (f"/{row.planned:g}" if row.planned else "")]
    if row.effort:
        words.append(row.effort)
    if row.complaints:
        words.append("complaints")
    return " ".join(words)


def _reported(coach: models.Coach, week: PlanWeek, rows: list[models.CoachCheckin]) -> dict[str, float | str]:
    """The week's actual amount and feedback line, by the kind of change."""
    labels = (coach.sheet_columns or {}).get("labels") or {}
    days = (coach.sheet_columns or {}).get("days") or []
    lines = []
    for row in rows:
        heading = labels.get(days[(row.day - week.start).days], "") if len(days) == 7 else ""
        lines.append(_describe(row, (heading.split() or [f"{row.day:%a}"])[0].strip(".:,").capitalize()))
    return {"actual": sum(row.actual or 0 for row in rows), "feedback": "; ".join(lines)}


def write_reports(db: Session, coach: models.Coach, week: PlanWeek, now: datetime) -> bool:
    """Write what was reported this week into the spreadsheet's own columns; returns whether Google answered.

    A cell is only written while it is empty or still holds what the coach wrote there last.
    """
    columns = coach.sheet_columns or {}
    kinds = [kind for kind in ("actual", "feedback") if columns.get(kind)]
    if coach.source != SHEET or not kinds:
        return True
    rows = [row for row in checkins(db, coach, week.start, week.end).values() if row.actual is not None]
    last = {
        change.kind: change
        for change in db.query(models.CoachChange)
        .filter(models.CoachChange.coach_id == coach.id, models.CoachChange.week_start == week.start)
        .filter(models.CoachChange.kind.in_(kinds))
        .order_by(models.CoachChange.id)
    }
    if not rows and not last:
        return True
    # Without any report left (a refused run), the cells the coach filled become empty again.
    values = _reported(coach, week, sorted(rows, key=lambda row: row.day)) if rows else dict.fromkeys(kinds)
    try:
        fresh = next((entry for entry in coach_sheet.load(db, coach, now) if entry.start == week.start), None)
        if fresh is None:
            return True
        writes = {
            kind: CellWrite(
                f"{coach.sheet_columns[kind]}{fresh.row}",
                unpack(last[kind].new_value) if kind in last else None,
                values[kind],
            )
            for kind in kinds
        }
        written = coach_sheet.write(db, coach, list(writes.values()))
    except SheetError as error:
        coach_sheet.failed(coach, error, now)
        db.commit()
        return False
    for kind, entry in writes.items():
        if entry.cell in written and not (kind in last and same_value(entry.expected, entry.new)):
            db.add(_change(coach, week.start, kind, entry))
    db.commit()
    return True


def _change(coach: models.Coach, week_start: date, kind: str, entry: CellWrite, **more: Any) -> models.CoachChange:
    return models.CoachChange(
        coach_id=coach.id,
        user_id=coach.user_id,
        kind=kind,
        week_start=week_start,
        cell=entry.cell,
        old_value=pack(entry.expected),
        new_value=pack(entry.new),
        **more,
    )


def shorten_next_week(db: Session, coach: models.Coach, review: models.CoachReview, now: datetime) -> None:
    """Apply a verdict to the days of the next week that are still ahead. Amounts only ever go down.

    The day of the goal, days Google calculates and days with text around the number stay as they are.
    """
    today = coach_service.local_now(coach, now).date()
    start = review.week_start + timedelta(days=7)
    if start + timedelta(days=6) <= today:
        review.cut_status = "none"
    elif coach.source == coach_service.WEEKLY:
        units = len((coach_service.week_of(db, coach, start) or PlanWeek(start)).units)
        fewer = coach_rules.fewer_units(units, review.cut_percent)
        if fewer < units:
            entry = CellWrite("", units, fewer)
            db.add(_change(coach, start, "target", entry, review_id=review.id))
        review.cut_status = "done"
    else:
        try:
            _shorten_sheet(db, coach, review, today, now)
        except SheetError as error:
            review.cut_status = "pending"
            coach_sheet.failed(coach, error, now)
    db.commit()


def _shorten_sheet(db: Session, coach: models.Coach, review: models.CoachReview, today: date, now: datetime) -> None:
    after = review.week_start + timedelta(days=7)
    week = next((entry for entry in coach_sheet.load(db, coach, now) if entry.start <= after <= entry.end), None)
    units: list[coach_plan.PlanUnit] = [
        unit
        for unit in (week.units if week else ())
        if unit.target and unit.cell and not unit.locked and unit.day > today and unit.day != coach.goal_date
    ]
    writes = {
        unit.day: CellWrite(unit.cell, unit.target, coach_rules.shortened(unit.target, review.cut_percent))
        for unit in units
    }
    writes = {day: entry for day, entry in writes.items() if entry.new < entry.expected}
    written = coach_sheet.write(db, coach, list(writes.values()))
    for day, entry in writes.items():
        if entry.cell in written:
            db.add(_change(coach, week.start, "target", entry, day=day, review_id=review.id))
    review.cut_status = "done"
    # Committed before the plan is read again: what was written must never lose its way back.
    db.commit()
    if written:
        reload(db, coach, now)


def undo(db: Session, coach: models.Coach, changes: list[models.CoachChange], now: datetime | None = None) -> None:
    """Put the old targets back, except where the owner has changed the value since.

    Raises:
        GoogleDriveError: When Google cannot be reached; nothing is undone then.
        PlanError: When the tab no longer holds the plan.
    """
    standing = [change for change in changes if change.status == APPLIED and change.kind == "target"]
    if coach.source != SHEET:
        for change in standing:
            change.status = UNDONE
        db.commit()
        return
    if not standing:
        return
    weeks = coach_sheet.load(db, coach, naive(now))
    cells = {unit.day: unit.cell for week in weeks for unit in week.units}
    # A day the owner has emptied or deleted is no longer in the plan. Its old address may belong to another week by
    # now, so nothing is written there.
    places = {change.id: cells[change.day] for change in standing if cells.get(change.day)}
    writes = [
        CellWrite(places[change.id], unpack(change.new_value), unpack(change.old_value))
        for change in standing
        if change.id in places
    ]
    written = coach_sheet.write(db, coach, writes)
    for change in standing:
        change.status = UNDONE if places.get(change.id) in written else OVERRULED
    db.commit()
    reload(db, coach, naive(now))


def reload(db: Session, coach: models.Coach, now: datetime) -> None:
    """Read the plan again after writing to it; what was written stands even if that fails."""
    try:
        coach_sheet.load(db, coach, now)
    except SheetError as error:
        coach_sheet.failed(coach, error, now)
    db.commit()
