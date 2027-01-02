"""A coach's spreadsheet: read the plan, and write single cells without ever overwriting the owner.

The spreadsheet stays the valid plan. Every write first reads the plan again and finds its cell by week and day, so
added rows do not matter, and then compares the cell with the value Janus last saw there: a cell the owner changed
in the meantime is left alone.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from janus import models
from janus.coaches import plan as coach_plan
from janus.coaches.plan import PlanError, PlanWeek
from janus.connectors.google_drive import GoogleDrive, GoogleDriveError, quote_tab
from janus.services import drive_service
from janus.time_utils import utcnow

#: How long to wait after Google could not be reached.
RETRY_AFTER = timedelta(minutes=30)

#: How many tabs a preview looks at, and the part of each that shows whether it holds a plan: the rows in which the
#: header may be, and the first weeks below it.
MAX_TABS = 10
TOP_AREA = f"A1:AZ{coach_plan.HEADER_SEARCH_ROWS + 6}"

#: Why a preview found no plan. Fixed texts: what an exception says never goes into the answer.
NO_COLUMNS = (
    "This tab needs one header row that names all seven weekdays, and a column with the first day of each week."
)
NO_WEEKS = "The tab has no rows with a date, so there is no plan to follow."

SheetError = (GoogleDriveError, PlanError)


@dataclass(frozen=True)
class CellWrite:
    """Put ``new`` into ``cell`` if it still holds ``expected``."""

    cell: str
    expected: float | str | None
    new: float | str | None


def same_value(left: Any, right: Any) -> bool:
    """Whether two cell values are the same; an empty cell equals ``None``, and ``45`` equals ``45.0``."""
    if left in (None, "") or right in (None, ""):
        return left in (None, "") and right in (None, "")
    if isinstance(left, int | float) and isinstance(right, int | float):
        return abs(left - right) < 1e-9
    return str(left).strip() == str(right).strip()


def pack(value: float | str | None) -> str:
    """A cell value as :class:`janus.models.CoachChange` stores it, keeping numbers and text apart."""
    return json.dumps(int(value) if isinstance(value, float) and value.is_integer() else value)


def unpack(value: str | None) -> Any:
    """The inverse of :func:`pack`."""
    return None if value is None else json.loads(value)


def cached_plan(coach: models.Coach) -> list[PlanWeek]:
    """The weeks last read from the spreadsheet."""
    return [PlanWeek.from_json(week) for week in coach.plan_cache or []]


def _sample(weeks: list[PlanWeek], today: date) -> list[dict[str, Any]]:
    """The planned days of this week, or of the nearest week that has any."""
    planned = [week for week in weeks if any(unit.target for unit in week.units)]
    if not planned:
        return []
    week = min(planned, key=lambda entry: (not entry.start <= today <= entry.end, abs((entry.start - today).days)))
    return [{"day": unit.day, "amount": unit.target} for unit in week.units if unit.target]


def _found_plan(drive: GoogleDrive, file_id: str, tab: str, columns: dict[str, Any], today: date) -> dict[str, Any]:
    grid = drive.values(file_id, f"{quote_tab(tab)}!{drive_service.SHEET_AREA}")
    weeks = coach_plan.parse_weeks(grid, [], columns)
    return {
        "tab": tab,
        "columns": columns,
        "labels": coach_plan.header_labels(grid, columns["header_row"]),
        "weeks": len(weeks),
        "first_week": min(week.start for week in weeks),
        "last_week": max(week.start for week in weeks),
        "sample": _sample(weeks, today),
        "error": None,
    }


def preview(
    db: Session, user_id: int, link_or_id: str, tab: str | None = None, today: date | None = None
) -> dict[str, Any]:
    """What a coach would make of a spreadsheet: its tabs, the detected columns and the weeks found.

    The first tab that holds a plan is chosen unless ``tab`` names one. ``error`` says why no plan was found. Takes two
    requests to Google for a spreadsheet without a plan and three for one with a plan, so that a list can be checked.
    """
    file_id = drive_service.file_id_of(link_or_id)
    drive = drive_service.open_drive(db, user_id)
    title, tabs = drive.spreadsheet(file_id)
    if tab is not None and tab not in tabs:
        raise GoogleDriveError("The spreadsheet has no tab with this name.")
    names = [tab] if tab else tabs[:MAX_TABS]
    problem: str | None = None
    result: dict[str, Any] = {"id": file_id, "title": title, "tabs": tabs}
    for name, top in zip(names, drive.tab_tops(file_id, names, TOP_AREA), strict=False):
        try:
            columns = coach_plan.detect_columns(top)
        except PlanError:
            problem = problem or NO_COLUMNS
            continue
        try:
            return {**result, **_found_plan(drive, file_id, name, columns, today or utcnow().date())}
        except PlanError:
            problem = problem or NO_WEEKS
    return {
        **result,
        "tab": names[0] if names else None,
        "columns": None,
        "labels": {},
        "weeks": 0,
        "first_week": None,
        "last_week": None,
        "sample": [],
        "error": problem or "The spreadsheet is empty.",
    }


def load(db: Session, coach: models.Coach, now: datetime) -> list[PlanWeek]:
    """Read the plan again and keep it as the coach's cache; no commit.

    Raises:
        GoogleDriveError: When Google cannot be reached or refuses.
        PlanError: When the tab no longer holds the plan the coach was set up with.
    """
    drive = drive_service.open_drive(db, coach.user_id)
    area = f"{quote_tab(coach.sheet_tab)}!{drive_service.SHEET_AREA}"
    grid = drive.values(coach.sheet_id, area)
    columns = dict(coach.sheet_columns or {})
    if "labels" not in columns:
        columns = coach_plan.with_labels(grid, columns)
    columns = coach_plan.locate_header(grid, columns)
    weeks = coach_plan.parse_weeks(grid, drive.values(coach.sheet_id, area, formulas=True), columns)
    coach.sheet_columns = columns
    coach.plan_cache = [week.as_json() for week in weeks]
    coach.synced_at = now
    coach.sync_error = None
    return weeks


def write(db: Session, coach: models.Coach, writes: list[CellWrite]) -> set[str]:
    """Write the cells that still hold what is expected; returns the cells now holding their new value.

    Raises:
        GoogleDriveError: When Google cannot be reached or refuses; nothing was written then.
    """
    if not writes:
        return set()
    drive = drive_service.open_drive(db, coach.user_id)
    current = drive.cells(coach.sheet_id, coach.sheet_tab, [write.cell for write in writes])
    pairs = list(zip(writes, current, strict=True))
    already = {write.cell for write, value in pairs if same_value(value, write.new)}
    values = {
        write.cell: write.new
        for write, value in pairs
        if write.cell not in already and same_value(value, write.expected)
    }
    drive.write_cells(coach.sheet_id, coach.sheet_tab, values)
    return already | set(values)


def failed(coach: models.Coach, error: Exception, now: datetime) -> None:
    """Remember why the spreadsheet could not be used, and when to try again; no commit."""
    coach.sync_error = str(error)[:300]
    coach.sync_due_at = now + RETRY_AFTER
