"""Reading a coach's plan out of a spreadsheet: find the columns, then turn rows into weeks. No network, no database.

The layout a coach understands is one row per week, with a column for the first day of the week and one column for
each weekday. A day cell holds the planned amount; an empty cell is a rest day. Everything else in the sheet is
left alone. The values are the owner's own text and are treated as data only.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

Grid = Sequence[Sequence[Any]]

#: How far down the header row may be, and the part of a tab that is read.
HEADER_SEARCH_ROWS = 20
MAX_ROWS = 400
MAX_COLUMNS = 52
TEXT_CHARS = 300

_SHEETS_EPOCH = date(1899, 12, 30)
_DAY_NAMES = (
    ("mo", "mon", "monday", "montag"),
    ("di", "tu", "tue", "tues", "tuesday", "dienstag"),
    ("mi", "we", "wed", "wednesday", "mittwoch"),
    ("do", "th", "thu", "thur", "thurs", "thursday", "donnerstag"),
    ("fr", "fri", "friday", "freitag"),
    ("sa", "sat", "saturday", "samstag", "sonnabend"),
    ("so", "su", "sun", "sunday", "sonntag"),
)
_WEEK_NAMES = ("von", "from", "start", "beginn", "week of", "woche ab", "monday of", "date", "datum")
_ACTUAL_NAMES = ("ist", "actual", "done")
_FEEDBACK_NAMES = ("feedback", "rpe", "comment", "kommentar", "bemerkung")
_NOTE_NAMES = ("fokus", "focus", "anpassung", "notiz", "note")
_NUMBER = re.compile(r"\d{1,5}(?:[.,]\d{1,2})?")
_COLUMN = re.compile(r"[A-Z]{1,2}")


class PlanError(ValueError):
    """The sheet does not have the expected layout; the message is shown to the user."""


@dataclass(frozen=True)
class PlanUnit:
    """One planned day. ``locked`` cells (a formula, or text around the number) are never rewritten."""

    day: date
    target: float | None
    cell: str | None = None
    text: str | None = None
    locked: bool = False


@dataclass(frozen=True)
class PlanWeek:
    """One week of the plan, starting on ``start``."""

    start: date
    units: tuple[PlanUnit, ...] = field(default_factory=tuple)
    row: int | None = None
    phase: str | None = None
    note: str | None = None

    @property
    def end(self) -> date:
        """The last day of the week."""
        return self.start + timedelta(days=6)

    def unit_on(self, day: date) -> PlanUnit | None:
        """The planned unit of ``day``, if there is one with an amount."""
        return next((unit for unit in self.units if unit.day == day and unit.target), None)

    def as_json(self) -> dict[str, Any]:
        """The week in the form ``Coach.plan_cache`` stores."""
        data = asdict(self)
        data["start"] = self.start.isoformat()
        data["units"] = [{**unit, "day": unit["day"].isoformat()} for unit in data["units"]]
        return data

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> PlanWeek:
        """Read a week back from ``Coach.plan_cache``."""
        units = tuple(PlanUnit(**{**unit, "day": date.fromisoformat(unit["day"])}) for unit in data["units"])
        return cls(**{**data, "start": date.fromisoformat(data["start"]), "units": units})


def column_letter(index: int) -> str:
    """``0`` is ``A``, ``26`` is ``AA``."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters


def letters_index(letters: str) -> int:
    """The inverse of :func:`column_letter`, for letters already known to be a column."""
    index = 0
    for char in letters:
        index = index * 26 + ord(char) - ord("A") + 1
    return index - 1


def column_index(letter: str) -> int:
    """The index of a column a coach may read; refuses anything that is not one or two letters."""
    if not isinstance(letter, str) or not _COLUMN.fullmatch(letter):
        raise PlanError(f"{letter!r} is not a column.")
    index = letters_index(letter)
    if index >= MAX_COLUMNS:
        raise PlanError(f"Column {letter} is outside the part of the sheet a coach reads.")
    return index


def _at(grid: Grid, row: int, column: int) -> Any:
    """The value at zero-based ``row`` and ``column``; Google leaves out trailing empty cells."""
    if row >= len(grid) or column >= len(grid[row]):
        return None
    return grid[row][column]


def _label(value: Any) -> str:
    return " ".join(str(value or "").replace("\n", " ").lower().split())


def _text(value: Any) -> str | None:
    return " ".join(str(value if value is not None else "").split())[:TEXT_CHARS] or None


def _starts_with(label: str, names: Sequence[str]) -> bool:
    return any(re.match(rf"{re.escape(name)}(?![a-zäöüß])", label) for name in names)


def read_day(value: Any) -> date | None:
    """A date cell: a serial number, ``dd.mm.yy``, ``dd.mm.yyyy`` or ISO."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, int | float):
        # Serials outside 2000..2100 are ordinary numbers, such as a week's number.
        return _SHEETS_EPOCH + timedelta(days=int(value)) if 36526 <= value <= 73415 else None
    text = str(value).strip()
    for pattern in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _find_header(grid: Grid) -> tuple[int, list[int]] | None:
    """The first row that names all seven weekdays, and their columns."""
    for row in range(min(len(grid), HEADER_SEARCH_ROWS)):
        labels = [_label(value) for value in grid[row][:MAX_COLUMNS]]
        days = [next((i for i, label in enumerate(labels) if _starts_with(label, names)), None) for names in _DAY_NAMES]
        found = [index for index in days if index is not None]
        if len(set(found)) == 7:
            return row, found
    return None


def detect_columns(grid: Grid) -> dict[str, Any]:
    """Guess which columns hold what, from the header row.

    Returns ``header_row`` (1-based), ``week``, ``days`` and, where found, ``actual``, ``feedback``, ``note`` and
    ``phase`` as column letters.

    Raises:
        PlanError: When no row names all weekdays, or no column holds the weeks' dates.
    """
    header = _find_header(grid)
    if header is None:
        raise PlanError("No row in this tab names all seven weekdays, so I cannot find the days of your plan.")
    row, days = header
    labels = [_label(value) for value in grid[row][:MAX_COLUMNS]]
    others = [(index, label) for index, label in enumerate(labels) if label and index not in days]
    weeks = [
        index
        for index, label in sorted(others, key=lambda entry: not _starts_with(entry[1], _WEEK_NAMES))
        if any(read_day(_at(grid, below, index)) for below in range(row + 1, min(len(grid), row + 6)))
    ]
    if not weeks:
        raise PlanError("No column with the first day of each week was found.")

    taken = {weeks[0]}

    def pick(names: Sequence[str], prefer: str = "", *, anywhere: bool = False) -> str | None:
        hits = [
            (index, label)
            for index, label in others
            if index not in taken and (any(name in label for name in names) if anywhere else _starts_with(label, names))
        ]
        hits.sort(key=lambda entry: not (prefer and prefer in entry[1]))
        if not hits:
            return None
        taken.add(hits[0][0])
        return column_letter(hits[0][0])

    return {
        "header_row": row + 1,
        "week": column_letter(weeks[0]),
        "days": [column_letter(index) for index in days],
        "actual": pick(_ACTUAL_NAMES, "min"),
        "feedback": pick(_FEEDBACK_NAMES, anywhere=True),
        "note": pick(_NOTE_NAMES, anywhere=True),
        "phase": pick(("phase",)),
    }


def check_columns(columns: dict[str, Any]) -> dict[str, Any]:
    """Validate a column mapping sent by a client.

    Raises:
        PlanError: When a column is missing, unreadable, or used for two things.
    """
    days = columns.get("days") or []
    if len(days) != 7:
        raise PlanError("A coach needs one column for each weekday.")
    optional = {name: columns.get(name) or None for name in ("actual", "feedback", "note", "phase")}
    used = _used({"week": columns.get("week"), "days": days, **optional})
    for letter in used:
        column_index(letter)
    if len(set(used)) != len(used):
        raise PlanError("Two parts of the plan point at the same column.")
    header_row = columns.get("header_row")
    if not isinstance(header_row, int) or not 1 <= header_row <= HEADER_SEARCH_ROWS:
        raise PlanError("The header row is missing.")
    return {"header_row": header_row, "week": columns["week"], "days": list(days), **optional}


def header_labels(grid: Grid, header_row: int) -> dict[str, str]:
    """The headings of a tab by column letter, for choosing a column by its name."""
    row = grid[header_row - 1] if header_row <= len(grid) else []
    return {column_letter(index): text for index, value in enumerate(row[:MAX_COLUMNS]) if (text := _text(value))}


def with_labels(grid: Grid, columns: dict[str, Any]) -> dict[str, Any]:
    """The mapping plus the header text of every column in it, so a later change of the layout is noticed."""
    row = columns["header_row"] - 1
    return {**columns, "labels": {letter: _label(_at(grid, row, column_index(letter))) for letter in _used(columns)}}


def _used(columns: dict[str, Any]) -> list[str]:
    optional = (columns.get(name) for name in ("actual", "feedback", "note", "phase"))
    return [columns["week"], *columns["days"], *(letter for letter in optional if letter)]


def locate_header(grid: Grid, columns: dict[str, Any]) -> dict[str, Any]:
    """The mapping with its header row found again, in case rows were added above it.

    Raises:
        PlanError: When the columns no longer have the headings they were set up with.
    """
    labels = columns.get("labels") or {}
    rows = [columns["header_row"] - 1, *range(min(len(grid), HEADER_SEARCH_ROWS))]
    for row in rows:
        if all(_label(_at(grid, row, column_index(letter))) == label for letter, label in labels.items()):
            return {**columns, "header_row": row + 1}
    raise PlanError("The columns of the sheet have changed. Set up the coach again so I do not write into a wrong one.")


def read_amount(value: Any) -> tuple[float | None, str | None]:
    """The planned amount of a day cell, and its text when it is not just a number."""
    if isinstance(value, bool) or value in (None, ""):
        return None, None
    if isinstance(value, int | float):
        return (float(value), None) if math.isfinite(value) and value > 0 else (None, None)
    text = _text(value)
    if text is None:
        return None, None
    match = _NUMBER.match(text)
    amount = float(match.group().replace(",", ".")) if match else None
    return (amount or None), text


def parse_weeks(grid: Grid, formulas: Grid, columns: dict[str, Any]) -> list[PlanWeek]:
    """Turn the rows below the header into weeks, oldest first; rows without a date are skipped.

    ``formulas`` is the same range read as formulas: a day that Google calculates is never rewritten.
    """
    week_column = column_index(columns["week"])
    day_columns = [column_index(letter) for letter in columns["days"]]

    def note(row: int, name: str) -> str | None:
        return _text(_at(grid, row, column_index(columns[name]))) if columns.get(name) else None

    weeks: dict[date, PlanWeek] = {}
    for row in range(columns["header_row"], min(len(grid), MAX_ROWS)):
        start = read_day(_at(grid, row, week_column))
        if start is None or start in weeks:
            continue
        units = []
        for offset, column in enumerate(day_columns):
            value = _at(grid, row, column)
            if value in (None, ""):
                continue
            # A zero stays a unit without an amount, so that its cell is still known.
            amount, text = read_amount(value)
            formula = str(_at(formulas, row, column) or "").startswith("=")
            cell = f"{column_letter(column)}{row + 1}"
            units.append(PlanUnit(start + timedelta(days=offset), amount, cell, text, formula or text is not None))
        weeks[start] = PlanWeek(start, tuple(units), row + 1, note(row, "phase"), note(row, "note"))
    if not weeks:
        raise PlanError("The tab has no rows with a date, so there is no plan to follow.")
    return [weeks[start] for start in sorted(weeks)]


def weekly_plan(start: date, units: int, amount: float) -> PlanWeek:
    """A week of a plan without fixed days: ``units`` units, any day."""
    return PlanWeek(start, tuple(PlanUnit(start, amount) for _ in range(units)))
