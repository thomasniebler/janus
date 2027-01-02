"""An invented training plan in a fake Google Drive, shared by the coach tests."""

from datetime import date, datetime

import pytest

from janus import models
from janus.coaches import plan as coach_plan
from janus.connectors.google_drive import GoogleDriveError
from janus.services import drive_service

SHEET_ID = "sheet-0000000000000000000000"
MONDAY = date(2027, 3, 1)
HEADER = ["KW", "Von", "Bis", "Phase", "Mo (min)", "Di", "Mi", "Do", "Fr", "Sa", "So", "Σ Soll", "Trainingsfokus"]
HEADER += ["Ist (min)", "Ist (km)", "RPE / Feedback"]


def at(day: int, clock: str) -> datetime:
    """A moment in March 2027, in UTC, which is also the test coach's clock."""
    return datetime.fromisoformat(f"2027-03-{day:02d}T{clock}")


def grid() -> list[list]:
    """Three weeks from Monday 1 March 2027: Tuesday, Thursday and Sunday, a race on the third Sunday."""
    return [
        ["Example plan"],
        ["Invented numbers"],
        list(HEADER),
        [9, "01.03.27", "07.03.27", "Base", "", 40, "", 45, "", "", 80, "=SUM(E4:K4)", "Easy running"],
        [10, "08.03.27", "14.03.27", "Base", "", 40, "", "45 hills", "", "", 90, "=SUM(E5:K5)", "Longer Sunday"],
        [11, "15.03.27", "21.03.27", "Race", "", 30, "", "=D1*2", "", "", 60, "=SUM(E6:K6)", "Race week"],
        ["* Notes at the end"],
    ]


class FakeDrive:
    """The part of ``GoogleDrive`` coaches use, on a grid in memory. Formulas evaluate to 100."""

    def __init__(self, tabs: dict[str, list[list]] | None = None) -> None:
        """Start on the given tabs."""
        self.tabs = tabs or {"Rules": [["Green", "Yellow"]], "Year": grid()}
        self.failing: str | None = None
        self.writes: list[dict] = []

    def _check(self) -> None:
        if self.failing:
            raise GoogleDriveError(self.failing)

    def spreadsheet(self, file_id):
        """Spreadsheet, as the real client does it."""
        self._check()
        return "Running 2027", list(self.tabs)

    def values(self, file_id, area, *, formulas=False):
        """Values, as the real client does it."""
        self._check()
        rows = self.tabs[area.split("!")[0].strip("'")]
        if formulas:
            return [list(row) for row in rows]
        return [[100 if str(value).startswith("=") else value for value in row] for row in rows]

    def tab_tops(self, file_id, tabs, area):
        """The first rows of several tabs, as the real client does it."""
        self._check()
        last = int(area.rsplit("AZ", 1)[1])
        return [self.values(file_id, f"'{tab}'!{area}")[:last] for tab in tabs]

    def _position(self, cell):
        letters = cell.rstrip("0123456789")
        return int(cell[len(letters) :]) - 1, coach_plan.column_index(letters)

    def cell(self, cell, tab="Year"):
        """Cell, as the real client does it."""
        row, column = self._position(cell)
        rows = self.tabs[tab]
        value = rows[row][column] if row < len(rows) and column < len(rows[row]) else None
        return None if value == "" else value

    def put(self, cell, value, tab="Year"):
        """Put, as the real client does it."""
        row, column = self._position(cell)
        line = self.tabs[tab][row]
        line.extend([""] * (column + 1 - len(line)))
        line[column] = "" if value is None else value

    def cells(self, file_id, tab, cells):
        """Cells, as the real client does it."""
        self._check()
        return [self.cell(cell, tab) for cell in cells]

    def write_cells(self, file_id, tab, values):
        """Write cells, as the real client does it."""
        self._check()
        if values:
            self.writes.append(dict(values))
        for cell, value in values.items():
            self.put(cell, value, tab)


@pytest.fixture
def drive(monkeypatch) -> FakeDrive:
    """The fake Drive behind every coach call."""
    fake = FakeDrive()
    monkeypatch.setattr(drive_service, "open_drive", lambda db, user_id: fake)
    return fake


@pytest.fixture
def runner(db) -> models.User:
    """The owner of the coaches."""
    user = models.User(username="runner", hashed_password="x")
    db.add(user)
    db.commit()
    return user


def sheet_values(**more) -> dict:
    """What the page sends to start a coach on the example plan."""
    return {
        "name": "Running",
        "source": "sheet",
        "unit": "min",
        "sheet_id": SHEET_ID,
        "sheet_title": "Running 2027",
        "sheet_tab": "Year",
        "sheet_columns": coach_plan.detect_columns(grid()),
        "timezone": "UTC",
        "ask_at": "19:30",
        **more,
    }


def weekly_values(**more) -> dict:
    """A coach without a spreadsheet: three times 20 minutes a week."""
    values = {"name": "Guitar", "source": "weekly", "unit": "min", "weekly_units": 3, "unit_amount": 20}
    return {**values, "timezone": "UTC", "ask_at": "19:30", **more}
