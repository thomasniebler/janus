"""Starting a coach from chat, and what a preview says about a sheet."""

from datetime import date

import pytest
from coach_fixtures import SHEET_ID, FakeDrive, drive, grid, runner  # noqa: F401 - fixtures

from janus import builtin_triggers, models
from janus.agent_toolboxes import coaches as coach_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.coaches import setup as coach_setup
from janus.coaches import sheet as coach_sheet


@pytest.fixture
def start(db, runner):  # noqa: F811
    """The tool that starts a coach."""
    (tool,) = coach_toolbox.build_coach_start_tools(ToolContext(db=db, user=runner))
    return lambda **arguments: tool.invoke(arguments)


def test_a_coach_starts_on_a_sheet_whose_columns_are_found(db, start, drive):  # noqa: F811
    """The model names only the sheet; code finds the tab and the columns."""
    started = start(
        name=" Running ", sheet=SHEET_ID, sheet_name="running 2027", goal="Run 20 km", goal_date="2027-05-16"
    )["started"]
    assert (started["name"], started["sheet_tab"], started["writes_reports"]) == ("Running", "Year", True)
    coach = db.query(models.Coach).one()
    assert (coach.sheet_id, coach.goal_date, coach.ask_at) == (SHEET_ID, date(2027, 5, 16), "19:30")
    assert "already a coach" in start(name="running", weekly_units=3, unit_amount=20)["error"]


def test_a_habit_starts_on_the_clock_of_the_briefing(db, start, runner):  # noqa: F811
    """The evening question must come in the owner's evening."""
    builtin_triggers.ensure_builtin_definitions(db, runner.id)
    builtin_triggers.adopt_client_timezone(db, runner.id, "Europe/Berlin")
    assert start(name="Guitar", weekly_units=3, unit_amount=20)["started"]["timezone"] == "Europe/Berlin"
    db.expire_all()
    db.query(models.Coach).one().timezone = "Europe/Lisbon"
    db.commit()
    assert coach_setup.owner_timezone(db, runner.id) == "Europe/Lisbon"


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({}, "how many units a week"),
        ({"weekly_units": 9, "unit_amount": 20}, "weekly_units"),
        ({"weekly_units": 3, "unit_amount": 20, "ask_at": "7 pm"}, "HH:MM"),
        ({"sheet": SHEET_ID, "sheet_name": "Running 2027", "tab": "Rules"}, "all seven weekdays"),
        ({"sheet": SHEET_ID, "sheet_name": "Groceries"}, "named “Running 2027”"),
        ({"sheet": SHEET_ID, "tab": "Nope"}, "no tab"),
        ({"sheet": "my plan"}, "not a link"),
    ],
)
def test_a_coach_that_does_not_fit_is_refused_with_the_reason(db, start, drive, arguments, message):  # noqa: F811
    """Nothing is stored, and the model hears what to ask for."""
    assert message in start(name="Running", **arguments)["error"]
    assert db.query(models.Coach).count() == 0


@pytest.mark.parametrize(
    ("today", "days"),
    [(date(2027, 3, 10), [9, 11, 14]), (date(2026, 1, 1), [2, 4, 7]), (date(2028, 1, 1), [16, 18, 21])],
)
def test_a_preview_shows_a_week_to_recognise_the_plan_by(db, runner, drive, today, days):  # noqa: F811
    """This week, or the nearest one of the plan."""
    found = coach_sheet.preview(db, runner.id, SHEET_ID, today=today)
    assert (found["weeks"], found["first_week"], found["last_week"]) == (3, date(2027, 3, 1), date(2027, 3, 15))
    assert [entry["day"].day for entry in found["sample"]] == days


def test_a_preview_takes_few_requests(db, runner, drive, monkeypatch):  # noqa: F811
    """A list of sheets is checked at once, and Google counts requests per minute."""
    drive.tabs = {**{f"Tab {number}": [["nothing"]] for number in range(8)}, "Year": grid()}
    calls = []
    for name in ("spreadsheet", "tab_tops"):
        real = getattr(FakeDrive, name)
        monkeypatch.setattr(
            FakeDrive, name, lambda self, *args, _real=real, _name=name: calls.append(_name) or _real(self, *args)
        )
    assert coach_sheet.preview(db, runner.id, SHEET_ID)["tab"] == "Year"
    assert calls == ["spreadsheet", "tab_tops"]


def test_a_preview_of_an_empty_plan_or_file(db, runner, drive):  # noqa: F811
    """A header without weeks, and a file without tabs."""
    rows = grid()
    drive.tabs = {"Year": rows[:3] + [[9, "01.03.27"]]}
    assert coach_sheet.preview(db, runner.id, SHEET_ID)["sample"] == []
    drive.tabs = {}
    assert coach_sheet.preview(db, runner.id, SHEET_ID)["error"] == "The spreadsheet is empty."
