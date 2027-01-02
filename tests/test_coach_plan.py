"""Reading a plan out of a spreadsheet, and the arithmetic behind the traffic light."""

from datetime import date

import pytest
from coach_fixtures import MONDAY, grid

from janus.coaches import plan as coach_plan
from janus.coaches import rules as coach_rules
from janus.coaches.plan import PlanError, PlanWeek
from janus.coaches.rules import DayFacts


def test_columns_are_found_by_their_headings():
    """Columns are found by their headings."""
    columns = coach_plan.detect_columns(grid())

    assert columns["header_row"] == 3
    assert columns["week"] == "B"
    assert columns["days"] == ["E", "F", "G", "H", "I", "J", "K"]
    assert (columns["actual"], columns["feedback"], columns["note"], columns["phase"]) == ("N", "P", "M", "D")
    assert coach_plan.check_columns(columns) == columns


def test_english_headings_and_serial_dates_work_too():
    """English headings and serial dates work too."""
    header = ["Week of", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Actual km", "Actual min"]
    rows = [header, [46447, 30, "", "", "", "", "", ""]]
    columns = coach_plan.detect_columns(rows)

    assert columns["actual"] == "J", "the column in minutes wins over the one in kilometres"
    week = coach_plan.parse_weeks(rows, [], columns)[0]
    assert (week.start, week.units[0].day, week.units[0].target) == (MONDAY, MONDAY, 30)


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([["Name", "Amount"], ["a", 1]], "names all seven weekdays"),
        ([["KW", "Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"], [9, 1, 2, 3, 4, 5, 6, 7]], "first day of each week"),
        ([], "names all seven weekdays"),
    ],
)
def test_other_layouts_are_refused_with_a_reason(rows, message):
    """Other layouts are refused with a reason."""
    with pytest.raises(PlanError, match=message):
        coach_plan.detect_columns(rows)


def test_weeks_keep_text_formulas_and_rest_days_apart():
    """Weeks keep text formulas and rest days apart."""
    rows = grid()
    values = [[60 if str(value).startswith("=") else value for value in row] for row in rows]
    first, second, third = coach_plan.parse_weeks(values, rows, coach_plan.detect_columns(rows))

    assert [(unit.day.day, unit.target, unit.cell) for unit in first.units] == [
        (2, 40, "F4"),
        (4, 45, "H4"),
        (7, 80, "K4"),
    ]
    assert (first.phase, first.note, first.end) == ("Base", "Easy running", date(2027, 3, 7))
    hills = second.unit_on(date(2027, 3, 11))
    assert (hills.target, hills.text, hills.locked) == (45, "45 hills", True)
    assert third.unit_on(date(2027, 3, 18)).locked, "a calculated amount is never rewritten"
    assert first.unit_on(date(2027, 3, 3)) is None
    assert PlanWeek.from_json(second.as_json()) == second


def test_a_moved_header_is_found_again_but_a_renamed_column_is_refused():
    """A moved header is found again but a renamed column is refused."""
    rows = grid()
    columns = coach_plan.with_labels(rows, coach_plan.detect_columns(rows))

    assert coach_plan.locate_header([["New line"], *rows], columns)["header_row"] == 4
    rows[2][4] = "Something else"
    with pytest.raises(PlanError, match="columns of the sheet have changed"):
        coach_plan.locate_header(rows, columns)


@pytest.mark.parametrize(
    "change", [{"days": ["E"] * 7}, {"days": ["E"]}, {"week": "1"}, {"week": "ZZ"}, {"header_row": 0}, {"actual": "B"}]
)
def test_a_wrong_mapping_is_refused(change):
    """A wrong mapping is refused."""
    with pytest.raises(PlanError):
        coach_plan.check_columns({**coach_plan.detect_columns(grid()), **change})


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (45, (45, None)),
        ("45 easy", (45, "45 easy")),
        ("7,5", (7.5, "7,5")),
        ("Race", (None, "Race")),
        ("", (None, None)),
        (-5, (None, None)),
        (True, (None, None)),
        (float("nan"), (None, None)),
        ("   ", (None, None)),
    ],
)
def test_day_cells(value, expected):
    """Day cells."""
    assert coach_plan.read_amount(value) == expected


def test_dates():
    """Dates."""
    assert (
        coach_plan.read_day("2027-03-01") == coach_plan.read_day("01.03.2027") == coach_plan.read_day(46447) == MONDAY
    )
    assert [coach_plan.read_day(value) for value in (9, None, True, "soon", "99.99.27")] == [None] * 5
    assert [coach_plan.column_letter(index) for index in (0, 25, 26, 51)] == ["A", "Z", "AA", "AZ"]


def _light(days, **more):
    verdict = coach_rules.assess(days, **more)
    return verdict.light, verdict.reasons, verdict.cut_percent


def test_the_light():
    """The light."""
    done = DayFacts(40, 40)
    assert _light([done, DayFacts(60, 60)]) == ("green", (), 0)
    assert _light([done, DayFacts(60, 0)]) == ("yellow", ("little_done",), 20)
    assert _light([done, DayFacts(60)]) == ("green", (), 0), "a day nobody reported is not held against the owner"
    assert _light([DayFacts(40), DayFacts(60)]) == ("unknown", (), 0)
    assert _light([DayFacts(40, 40, "hard")] * 3) == ("yellow", ("many_hard",), 20)
    assert _light([DayFacts(40, 40, "hard")] * 2) == ("green", (), 0)
    assert _light([done], sleep="bad", stress="high") == ("yellow", ("tired",), 20)
    assert _light([done], sleep="bad", stress="low") == ("green", (), 0)
    assert _light([done], on_hold=True) == ("red", ("complaints",), 50)


def test_rules_stay_inside_their_ranges():
    """Rules stay inside their ranges."""
    rules = coach_rules.rules_of({"yellow_cut": 900, "max_hard": 0, "red_cut": True, "other": 1})
    assert rules == {"min_done_percent": 70, "max_hard": 1, "yellow_cut": 50, "red_cut": 50}


@pytest.mark.parametrize(
    ("amount", "cut", "expected"), [(80, 20, 60), (45, 20, 35), (45, 0, 45), (12, 50, 5), (5, 50, 2.5), (8, 100, 0)]
)
def test_shortening_rounds_down(amount, cut, expected):
    """Shortening rounds down."""
    assert coach_rules.shortened(amount, cut) == expected


def test_a_coach_can_never_increase():
    """A coach can never increase."""
    for amount in (0.4, 1, 7.5, 12, 45, 180):
        for cut in range(-20, 140, 7):
            assert 0 <= coach_rules.shortened(amount, cut) <= amount
    assert [coach_rules.fewer_units(3, cut) for cut in (0, 20, 50, 100)] == [3, 2, 1, 0]
    assert coach_rules.fewer_units(1, 50) == 1


def test_two_letter_english_weekdays_are_found():
    """A header in short English names, as many calendars print it, is a plan too."""
    grid = [["Week", "From", "Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], [9, "2027-03-01", "", 40, "", "", "", "", 80]]
    assert coach_plan.detect_columns(grid)["days"] == ["C", "D", "E", "F", "G", "H", "I"]
