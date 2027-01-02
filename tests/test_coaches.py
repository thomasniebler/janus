"""The rhythm of a coach: its evening question, the weekly verdict, and what it writes into the plan."""

from datetime import date, timedelta

import pytest
from coach_fixtures import at, drive, runner, sheet_values, weekly_values  # noqa: F401 - fixtures

from janus import models
from janus.coaches import changes as coach_changes
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import service as coach_service
from janus.coaches import status as coach_status
from janus.coaches.plan import PlanError
from janus.coaches.service import CoachError
from janus.connectors.google_drive import GoogleDriveError
from janus.services import vacation_service


@pytest.fixture
def coach(db, runner, drive) -> models.Coach:  # noqa: F811
    """A running coach on the example sheet, started on Monday 1 March 2027."""
    return coach_service.create(db, runner.id, sheet_values(), now=at(1, "08:00"))


@pytest.fixture
def guitar(db, runner) -> models.Coach:  # noqa: F811
    """A coach without a spreadsheet, started the same Monday."""
    return coach_service.create(db, runner.id, weekly_values(), now=at(1, "08:00"))


def _questions(db, coach):
    rows = db.query(models.CoachCheckin).filter_by(coach_id=coach.id).order_by(models.CoachCheckin.day)
    return [(row.day.day, row.kind, row.status) for row in rows]


def _report(db, coach, day, result="as_planned", clock="20:00", **more):
    return coach_rhythm.answer(db, coach, date(2027, 3, day), {"result": result, **more}, now=at(day, clock))


def _good_week(db, coach):
    _report(db, coach, 2)
    _report(db, coach, 4)
    return _report(db, coach, 7, sleep="good", stress="low")


# --- the evening question ---------------------------------------------------------------------------------------


def test_asks_only_on_training_evenings_and_once(db, coach):
    """Asks only on training evenings and once."""
    for moment in (at(1, "21:00"), at(2, "19:29"), at(2, "19:30"), at(2, "19:31"), at(2, "23:00"), at(3, "20:00")):
        coach_rhythm.run_due(db, now=moment)

    assert _questions(db, coach) == [(2, "unit", "open")]
    question = coach_rhythm.open_question(db, coach, at(3, "20:00"))
    assert question.planned == 40


def test_the_question_uses_the_coachs_own_clock(db, coach):
    """The question uses the coach's own clock."""
    coach.timezone = "Asia/Tokyo"
    db.commit()
    coach_rhythm.run_due(db, now=at(2, "10:29"))
    assert _questions(db, coach) == []
    coach_rhythm.run_due(db, now=at(2, "10:30"))
    assert _questions(db, coach) == [(2, "unit", "open")]


def test_a_change_in_the_sheet_counts_before_the_question(db, coach, drive):  # noqa: F811
    """A change in the sheet counts before the question."""
    drive.put("F4", None)
    drive.put("G4", 25)
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    coach_rhythm.run_due(db, now=at(3, "20:00"))

    assert _questions(db, coach) == [(3, "unit", "open")]


def test_a_new_question_closes_the_old_one_and_three_silent_days_leave_only_the_week(db, coach, drive):  # noqa: F811
    """A new question closes the old one and three silent days leave only the week."""
    for day in (1, 2, 3, 4, 5, 6):
        drive.put(f"{'EFGHIJ'[day - 1]}4", 30)
        coach_rhythm.run_due(db, now=at(day, "20:00"))
    coach_rhythm.run_due(db, now=at(7, "20:00"))

    assert _questions(db, coach) == [
        (1, "unit", "expired"),
        (2, "unit", "expired"),
        (3, "unit", "expired"),
        (7, "week", "open"),
    ]


def test_silent_on_vacation_while_paused_and_without_a_plan(db, coach):
    """Silent on vacation while paused and without a plan."""
    vacation_service.plan(db, coach.user_id, date(2027, 3, 2), date(2027, 3, 3), "UTC", now=at(2, "06:00"))
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    coach_service.update(db, coach, {"status": "paused"})
    coach_rhythm.run_due(db, now=at(4, "20:00"))
    coach_service.update(db, coach, {"status": "active"})
    coach_rhythm.run_due(db, now=at(30, "20:00"))

    assert _questions(db, coach) == []


def test_pausing_closes_the_open_question(db, coach):
    """Pausing closes the open question."""
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    coach_service.update(db, coach, {"status": "paused"})
    assert _questions(db, coach) == [(2, "unit", "expired")]


def test_without_google_the_last_known_plan_is_used(db, coach, drive):  # noqa: F811
    """Without Google the last known plan is used."""
    drive.failing = "Google is busy right now."
    coach_rhythm.run_due(db, now=at(2, "20:00"))

    assert _questions(db, coach) == [(2, "unit", "open")]
    assert coach.sync_error == "Google is busy right now."
    drive.failing = None
    coach_rhythm.run_due(db, now=at(2, "20:10"))
    assert coach.sync_error is not None, "not before the waiting time is over"
    coach_rhythm.run_due(db, now=at(2, "20:31"))
    assert (coach.sync_error, coach.sync_due_at) == (None, None)


def test_one_broken_coach_does_not_stop_the_others(db, coach, guitar, monkeypatch):
    """One broken coach does not stop the others."""
    real = coach_rhythm._ask

    def ask(db, coach_, now):
        if coach_.id == coach.id:
            raise RuntimeError("broken")
        real(db, coach_, now)

    monkeypatch.setattr(coach_rhythm, "_ask", ask)
    coach_rhythm.run_due(db, now=at(5, "20:00"))
    assert _questions(db, guitar) == [(5, "unit", "open")]


# --- answers ----------------------------------------------------------------------------------------------------


def test_answers_go_into_the_sheets_own_columns(db, coach, drive):  # noqa: F811
    """Answers go into the sheet's own columns."""
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    _report(db, coach, 2, effort="hard")
    assert (drive.cell("N4"), drive.cell("P4")) == (40, "Di 40/40 hard")

    _report(db, coach, 4, "shorter", actual=30, complaints=True)
    assert (drive.cell("N4"), drive.cell("P4")) == (70, "Di 40/40 hard; Do 30/45 complaints")
    assert _questions(db, coach) == [(2, "unit", "answered"), (4, "unit", "answered")]
    assert coach.on_hold_since == date(2027, 3, 4)
    assert drive.cell("F4") == 40, "the plan itself is not touched by a report"


def test_a_cell_the_owner_filled_in_is_never_overwritten(db, coach, drive):  # noqa: F811
    """A cell the owner filled in is never overwritten."""
    drive.put("N4", 55)
    _report(db, coach, 2)
    assert (drive.cell("N4"), drive.cell("P4")) == (55, "Di 40/40")

    drive.put("P4", "felt great")
    _report(db, coach, 4)
    assert (drive.cell("N4"), drive.cell("P4")) == (55, "felt great")


def test_rows_added_to_the_sheet_do_not_misplace_a_report(db, coach, drive):  # noqa: F811
    """Rows added to the sheet do not misplace a report."""
    drive.tabs["Year"].insert(1, ["A new line"])
    _report(db, coach, 2)
    assert (drive.cell("N5"), drive.cell("P5")) == (40, "Di 40/40")


def test_a_changed_layout_stops_all_writing(db, coach, drive):  # noqa: F811
    """A changed layout stops all writing."""
    drive.tabs["Year"][2][13] = "Shoes"
    _report(db, coach, 2)

    assert drive.writes == []
    assert "columns of the sheet have changed" in coach.sync_error


def test_a_report_google_missed_is_written_later(db, coach, drive):  # noqa: F811
    """A report Google missed is written later."""
    drive.failing = "Google is busy right now."
    _report(db, coach, 2)
    assert coach.sync_error
    drive.failing = None
    coach_rhythm.run_due(db, now=at(2, "20:45"))
    assert drive.cell("N4") == 40


def test_an_answer_can_be_corrected_until_the_week_is_closed(db, coach, drive):  # noqa: F811
    """An answer can be corrected until the week is closed."""
    _report(db, coach, 2)
    coach_rhythm.answer(db, coach, date(2027, 3, 2), {"result": "dropped"}, now=at(3, "09:00"))
    assert drive.cell("N4") == 0

    _report(db, coach, 7)
    with pytest.raises(CoachError, match="already closed"):
        coach_rhythm.answer(db, coach, date(2027, 3, 2), {"result": "as_planned"}, now=at(7, "21:00"))


@pytest.mark.parametrize(
    ("day", "values"),
    [
        (3, {"result": "as_planned"}),  # a rest day has no planned amount
        (2, {"result": "shorter"}),
        (2, {}),
        (9, {"result": "as_planned"}),  # tomorrow and later
    ],
)
def test_incomplete_or_impossible_reports_are_refused(db, coach, day, values):
    """Incomplete or impossible reports are refused."""
    with pytest.raises(CoachError):
        coach_rhythm.answer(db, coach, date(2027, 3, day), values, now=at(4, "20:00"))


def test_a_day_before_the_coach_started_cannot_be_reported(db, runner, drive):  # noqa: F811
    """A day before the coach started cannot be reported."""
    late = coach_service.create(db, runner.id, sheet_values(), now=at(4, "08:00"))
    with pytest.raises(CoachError):
        coach_rhythm.answer(db, late, date(2027, 3, 2), {"result": "as_planned"}, now=at(4, "20:00"))


# --- the weekly verdict -----------------------------------------------------------------------------------------


def test_a_good_week_is_green_and_changes_nothing(db, coach, drive):  # noqa: F811
    """A good week is green and changes nothing."""
    review = _good_week(db, coach)

    assert (review.light, review.planned, review.actual, review.units_done, review.cut_status) == (
        "green",
        165,
        165,
        3,
        "none",
    )
    assert [drive.cell(cell) for cell in ("F5", "H5", "K5")] == [40, "45 hills", 90]


def test_a_yellow_week_shortens_the_next_one_and_can_be_undone(db, coach, drive):  # noqa: F811
    """A yellow week shortens the next one and can be undone."""
    _report(db, coach, 2, "dropped")
    _report(db, coach, 4, "dropped")
    review = _report(db, coach, 7)

    assert (review.light, review.reasons, review.cut_status) == ("yellow", ["little_done"], "done")
    # 20 % less, rounded down; the cell with text around its number stays.
    assert [drive.cell(cell) for cell in ("F5", "H5", "K5")] == [30, "45 hills", 70]
    info = coach_status.get_info(db, coach, at(7, "21:00"))
    assert [(day.day.day, day.planned, day.planned_before) for day in info.next_week.days] == [
        (9, 30, 40),
        (11, 45, None),
        (14, 70, 90),
    ]
    assert all(change.can_undo for change in info.changes)

    drive.put("K5", 100)
    changes = coach_service.target_changes(db, coach, since=date(2027, 3, 8))
    coach_changes.undo(db, coach, changes, at(7, "21:00"))
    assert [drive.cell(cell) for cell in ("F5", "K5")] == [40, 100], "the owner's own change wins"
    assert {change.status for change in changes} == {"undone", "overruled"}
    coach_changes.undo(db, coach, changes, at(7, "21:05"))
    assert drive.cell("F5") == 40


def test_a_coach_without_the_permission_only_suggests(db, coach, drive):  # noqa: F811
    """A coach without the permission only suggests."""
    coach_service.update(db, coach, {"may_shorten": False})
    review = coach_rhythm.answer(db, coach, date(2027, 3, 7), {"result": "dropped"}, now=at(7, "20:00"))
    assert (review.light, review.cut_status, drive.cell("F5")) == ("yellow", "suggested", 40)

    coach_changes.shorten_next_week(db, coach, review, at(7, "20:05"))
    assert (review.cut_status, drive.cell("F5")) == ("done", 30)


def test_the_race_and_calculated_days_are_never_shortened(db, coach, drive):  # noqa: F811
    """The race and calculated days are never shortened."""
    coach_service.update(db, coach, {"goal_date": date(2027, 3, 21)})
    coach_rhythm.answer(db, coach, date(2027, 3, 14), {"result": "dropped"}, now=at(14, "20:00"))

    assert [drive.cell(cell) for cell in ("F6", "H6", "K6")] == [20, "=D1*2", 60]


def test_shortening_waits_for_google(db, coach, drive):  # noqa: F811
    """Shortening waits for Google."""
    drive.failing = "Google is busy right now."
    review = coach_rhythm.answer(db, coach, date(2027, 3, 7), {"result": "dropped"}, now=at(7, "20:00"))
    assert review.cut_status == "pending"

    drive.failing = None
    coach_rhythm.run_due(db, now=at(8, "09:00"))
    assert (review.cut_status, drive.cell("F5"), drive.cell("N4")) == ("done", 30, 0)


def test_shortening_that_waited_too_long_is_given_up(db, coach, drive):  # noqa: F811
    """Shortening that waited too long is given up."""
    drive.failing = "Google is busy right now."
    review = coach_rhythm.answer(db, coach, date(2027, 3, 7), {"result": "dropped"}, now=at(7, "20:00"))
    drive.failing = None
    coach_changes.shorten_next_week(db, coach, review, at(14, "20:00"))
    assert (review.cut_status, drive.cell("K5")) == ("none", 90)


def test_an_unanswered_week_is_judged_on_monday_noon(db, coach):
    """An unanswered week is judged on monday noon."""
    _report(db, coach, 2)
    coach_rhythm.run_due(db, now=at(7, "20:00"))
    coach_rhythm.run_due(db, now=at(8, "11:59"))
    assert coach_rhythm.review_of(db, coach, date(2027, 3, 1)) is None

    coach_rhythm.run_due(db, now=at(8, "12:00"))
    coach_rhythm.run_due(db, now=at(8, "12:01"))
    review = coach_rhythm.review_of(db, coach, date(2027, 3, 1))
    assert (review.light, review.units_planned, review.units_done) == ("green", 3, 1)
    assert _questions(db, coach)[-1] == (7, "week", "expired")
    assert db.query(models.CoachReview).count() == 1


def test_a_week_without_any_answer_has_no_light(db, coach, drive):  # noqa: F811
    """A week without any answer has no light."""
    coach_rhythm.run_due(db, now=at(8, "12:00"))
    review = coach_rhythm.review_of(db, coach, date(2027, 3, 1))
    assert (review.light, review.cut_status, drive.writes) == ("unknown", "none", [])


def test_skipping_the_weekly_question_closes_the_week_kindly(db, coach):
    """Skipping the weekly question closes the week kindly."""
    _report(db, coach, 2)
    coach_rhythm.run_due(db, now=at(7, "20:00"))
    question = coach_rhythm.open_question(db, coach, at(7, "20:00"))
    coach_rhythm.skip(db, coach, question, at(7, "20:01"))

    assert coach_rhythm.review_of(db, coach, date(2027, 3, 1)).light == "green"
    with pytest.raises(CoachError):
        coach_rhythm.skip(db, coach, question, at(7, "20:02"))


# --- complaints -------------------------------------------------------------------------------------------------


def test_complaints_hold_the_plan_until_they_are_gone(db, coach, drive):  # noqa: F811
    """Complaints hold the plan until they are gone."""
    _report(db, coach, 2, complaints=True)
    coach_rhythm.run_due(db, now=at(4, "20:00"))
    assert coach_rhythm.open_question(db, coach, at(4, "20:00")).kind == "hold"
    coach_rhythm.settle_hold(db, coach, gone=False, now=at(4, "20:01"))
    assert coach.on_hold_since == date(2027, 3, 2)

    coach_rhythm.run_due(db, now=at(7, "20:00"))
    coach_rhythm.settle_hold(db, coach, gone=False, now=at(7, "20:01"))
    review = coach_rhythm.review_of(db, coach, date(2027, 3, 1))
    assert (review.light, review.cut_percent) == ("red", 50)
    assert [drive.cell(cell) for cell in ("F5", "K5")] == [20, 45]

    coach_rhythm.settle_hold(db, coach, gone=True, full_plan=True, now=at(8, "09:00"))
    assert coach.on_hold_since is None
    assert [drive.cell(cell) for cell in ("F5", "K5")] == [40, 90]


def test_gone_but_short_keeps_the_next_week_reduced(db, coach, drive):  # noqa: F811
    """Gone but short keeps the next week reduced."""
    _report(db, coach, 2, complaints=True)
    coach_rhythm.run_due(db, now=at(7, "20:00"))
    coach_rhythm.settle_hold(db, coach, gone=True, now=at(7, "20:01"))
    assert (coach.on_hold_since, drive.cell("F5")) == (None, 20)


def test_back_to_the_full_plan_on_sunday_is_not_shortened_right_away(db, coach, drive):  # noqa: F811
    """Back to the full plan on sunday is not shortened right away."""
    _report(db, coach, 2, complaints=True)
    coach_rhythm.run_due(db, now=at(7, "20:00"))
    coach_rhythm.settle_hold(db, coach, gone=True, full_plan=True, now=at(7, "20:01"))
    assert (coach_rhythm.review_of(db, coach, date(2027, 3, 1)).light, drive.cell("F5")) == ("green", 40)


def test_the_hold_stays_when_the_full_plan_cannot_be_restored(db, coach, drive):  # noqa: F811
    """The hold stays when the full plan cannot be restored."""
    _report(db, coach, 7, complaints=True)
    drive.failing = "Google is busy right now."
    with pytest.raises(GoogleDriveError):
        coach_rhythm.settle_hold(db, coach, gone=True, full_plan=True, now=at(8, "09:00"))
    assert coach.on_hold_since is not None


# --- a coach without a spreadsheet ------------------------------------------------------------------------------


def test_a_weekly_number_is_only_asked_about_when_it_gets_tight(db, guitar):
    """A weekly number is only asked about when it gets tight."""
    _report(db, guitar, 1)
    for day in (2, 3, 4, 5):
        coach_rhythm.run_due(db, now=at(day, "20:00"))
    assert _questions(db, guitar) == [(1, "unit", "answered")]
    coach_rhythm.run_due(db, now=at(6, "20:00"))
    assert _questions(db, guitar)[-1] == (6, "unit", "open")


def test_a_missed_weekly_number_lowers_the_next_one(db, guitar):
    """A missed weekly number lowers the next one."""
    _report(db, guitar, 1)
    review = _report(db, guitar, 7, "dropped", sleep="medium", stress="medium")

    assert (review.light, review.units_planned, review.units_done, review.cut_status) == ("yellow", 3, 1, "done")
    info = coach_status.get_info(db, guitar, at(7, "21:00"))
    assert (info.next_week.units_planned, info.next_week.planned) == (2, 40)
    assert [(change.old, change.new) for change in info.changes] == [(3, 2)]
    coach_changes.undo(db, guitar, coach_service.target_changes(db, guitar, since=date(2027, 3, 8)))
    assert len(coach_service.week_of(db, guitar, date(2027, 3, 8)).units) == 3


def test_a_weekly_number_reached_leaves_only_the_weekly_questions(db, guitar):
    """A weekly number reached leaves only the weekly questions."""
    for day in (1, 2, 3):
        _report(db, guitar, day)
    coach_rhythm.run_due(db, now=at(7, "20:00"))
    question = coach_rhythm.open_question(db, guitar, at(7, "20:00"))
    assert (question.kind, question.planned) == ("week", None)
    review = coach_rhythm.answer(db, guitar, date(2027, 3, 7), {"sleep": "bad", "stress": "high"}, now=at(7, "20:01"))
    assert (review.light, review.reasons, review.units_done) == ("yellow", ["tired"], 3)


# --- files ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        weekly_values(unit_amount=None),
        weekly_values(timezone="Mars/Base"),
        weekly_values(ask_at="25:00"),
        sheet_values(sheet_tab=None),
    ],
)
def test_a_coach_that_makes_no_sense_is_refused(db, runner, drive, values):  # noqa: F811
    """A coach that makes no sense is refused."""
    with pytest.raises(CoachError):
        coach_service.create(db, runner.id, values)
    assert db.query(models.Coach).count() == 0


def test_a_coach_never_starts_on_an_unreadable_plan(db, runner, drive):  # noqa: F811
    """A coach never starts on an unreadable plan."""
    drive.tabs["Year"] = [["empty"]]
    with pytest.raises(PlanError):
        coach_service.create(db, runner.id, sheet_values())


def test_the_number_of_coaches_is_limited(db, runner):  # noqa: F811
    """The number of coaches is limited."""
    for _ in range(coach_service.MAX_COACHES):
        coach_service.create(db, runner.id, weekly_values())
    with pytest.raises(CoachError, match="At most"):
        coach_service.create(db, runner.id, weekly_values())


def test_deleting_a_coach_leaves_other_coaches_and_the_sheet(db, coach, guitar, drive):  # noqa: F811
    """Deleting a coach leaves other coaches and the sheet."""
    _report(db, coach, 7, "dropped")
    _report(db, guitar, 1)
    before = [list(row) for row in drive.tabs["Year"]]
    coach_service.delete(db, coach)

    assert drive.tabs["Year"] == before
    assert [row.coach_id for row in db.query(models.CoachCheckin)] == [guitar.id]
    assert db.query(models.CoachChange).count() + db.query(models.CoachReview).count() == 0
    coach_service.delete_all_for_user(db, guitar.user_id)
    db.commit()
    assert db.query(models.Coach).count() + db.query(models.CoachCheckin).count() == 0


def test_settings_keep_the_other_rules(db, coach):
    """Settings keep the other rules."""
    coach_service.update(db, coach, {"rules": {"yellow_cut": 10}, "weekly_units": 5})
    coach_service.update(db, coach, {"rules": {"max_hard": 3}})
    assert (coach.rules["yellow_cut"], coach.rules["max_hard"], coach.weekly_units) == (10, 3, None)


def test_a_week_over_several_months_stays_quiet_and_consistent(db, coach):
    """A plan that has ended asks nothing and fails nothing."""
    moment = at(1, "20:00")
    for _ in range(60):
        coach_rhythm.run_due(db, now=moment)
        moment += timedelta(days=1)
    assert max(row.day for row in db.query(models.CoachCheckin)) <= date(2027, 3, 21)
    assert db.query(models.CoachReview).count() == 3


# --- regressions ------------------------------------------------------------------------------------------------


def test_the_worker_runs_on_the_real_clock(db, coach):
    """Without an explicit time, stored timestamps are compared in the same form, so no coach fails on them."""
    now = coach_service.naive(None)
    assert now.tzinfo is None
    coach.synced_at = now - timedelta(hours=2)
    coach.sync_due_at = now - timedelta(minutes=1)
    db.commit()
    db.expire_all()

    coach_rhythm.run_due(db)

    db.expire_all()
    assert coach.sync_due_at is None
    assert coach.synced_at >= now


def test_undo_never_writes_into_the_row_that_took_a_deleted_weeks_place(db, coach, drive):  # noqa: F811
    """The row of the shortened week is gone; the next week's 30 minutes now stand at its old address."""
    _report(db, coach, 2, "dropped")
    _report(db, coach, 4, "dropped")
    _report(db, coach, 7)
    assert drive.cell("F5") == 30
    del drive.tabs["Year"][4]
    assert drive.cell("F5") == 30, "the same amount, but of another week"

    changes = coach_service.target_changes(db, coach, since=date(2027, 3, 8))
    coach_changes.undo(db, coach, changes, at(7, "21:00"))

    assert drive.cell("F5") == 30
    assert {change.status for change in changes} == {"overruled"}


def test_a_dropped_unit_still_counts_as_left(db, guitar):
    """Three units not done leave three to do, so the coach asks once the days get tight."""
    for day in (1, 2, 3):
        _report(db, guitar, day, "dropped")
    coach_rhythm.run_due(db, now=at(5, "20:00"))
    assert _questions(db, guitar)[-1] == (5, "unit", "open")


@pytest.mark.parametrize("reports", [True, False])
def test_a_week_is_judged_by_the_sheet_as_it_is_now(db, coach, drive, reports):  # noqa: F811
    """The owner lowered this week's targets after the last read; the verdict follows them."""
    if not reports:
        coach.sheet_columns = {**coach.sheet_columns, "actual": None, "feedback": None}
        db.commit()
    for cell in ("F4", "H4", "K4"):
        drive.put(cell, 20)
    _report(db, coach, 2, "shorter", actual=20)
    _report(db, coach, 4, "shorter", actual=20)
    review = _report(db, coach, 7, "shorter", actual=20)
    assert (review.light, review.planned) == ("green", 60)
