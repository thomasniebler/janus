"""A second kind of coach is only a definition: the same modules ask, judge and shorten by it."""

from datetime import date

import pytest
from coach_fixtures import at, runner, weekly_values  # noqa: F401 - fixtures

from janus.coaches import definitions as coach_definitions
from janus.coaches import questions as coach_questions
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import service as coach_service
from janus.coaches import status as coach_status
from janus.coaches import watch as coach_watch
from janus.coaches.definitions import CoachDefinition
from janus.coaches.service import CoachError

#: Practising an instrument: nothing hurts, nobody sleeps badly for it, and no watch counts it.
PRACTICE = CoachDefinition(
    kind="practice",
    label="Practice",
    sources=("weekly",),
    unit_title="Did you practise today?",
    hold_title="unused",
    week_title="How was your week of practice?",
    asks_effort=False,
    asks_complaints=False,
    week_asks=(),
    default_rules={"min_done_percent": 50, "max_hard": 7, "yellow_cut": 30, "red_cut": 50},
)


@pytest.fixture
def practice(db, runner, monkeypatch):  # noqa: F811
    """A coach of the second kind, registered for this test only."""
    monkeypatch.setitem(coach_definitions.DEFINITIONS, PRACTICE.kind, PRACTICE)
    return coach_service.create(db, runner.id, {**weekly_values(), "kind": "practice"}, now=at(1, "08:00"))


def _report(db, coach, day, result="as_planned", **more):
    return coach_rhythm.answer(db, coach, date(2027, 3, day), {"result": result, **more}, now=at(day, "20:00"))


def test_the_training_coach_is_the_default_and_keeps_its_parts(db, runner):  # noqa: F811
    """Every coach made without a kind is a training coach, with the questions and limits it always had."""
    coach = coach_service.create(db, runner.id, weekly_values(), now=at(1, "08:00"))
    kind = coach_status.get_info(db, coach, at(1, "09:00")).definition

    assert coach.kind == "training"
    assert coach_definitions.of(coach) is coach_definitions.TRAINING
    assert (kind.asks_effort, kind.asks_complaints, kind.asks_sleep, kind.asks_stress) == (True, True, True, True)
    assert coach.rules == {"min_done_percent": 70, "max_hard": 2, "yellow_cut": 20, "red_cut": 50}
    assert "definition" not in coach_status.for_model(coach_status.get_info(db, coach, at(1, "09:00")))


def test_a_new_kind_starts_with_its_own_limits_and_plan_sources(db, runner, practice):  # noqa: F811
    """Plan source and the limits of the verdict come from the definition."""
    assert practice.kind == "practice"
    assert practice.rules["min_done_percent"] == 50
    assert practice.rules["yellow_cut"] == 30

    with pytest.raises(CoachError, match="cannot take its plan from there"):
        coach_service.create(db, runner.id, {**weekly_values(), "name": "Piano", "kind": "practice", "source": "sheet"})
    with pytest.raises(CoachError, match="no coach of the kind"):
        coach_service.create(db, runner.id, {**weekly_values(), "name": "Chess", "kind": "chess"})


def test_it_asks_in_its_own_words_and_takes_only_what_it_asks(db, practice):
    """The evening question: no effort, no complaints, so nothing can put this plan on hold."""
    coach_rhythm.run_due(db, at(6, "20:00"))
    (_coach, row, title) = coach_questions.waiting(db, practice.user_id)[0]
    assert title == "Did you practise today?"

    _report(db, practice, row.day.day, effort="hard", complaints=True, sleep="bad", stress="high")

    db.refresh(row)
    assert (row.effort, row.complaints, row.sleep, row.stress) == (None, False, None, None)
    assert practice.on_hold_since is None
    kind = coach_status.get_info(db, practice, at(6, "21:00")).definition
    assert (kind.label, kind.asks_effort, kind.asks_complaints, kind.asks_sleep, kind.asks_stress) == (
        "Practice",
        False,
        False,
        False,
        False,
    )


def test_its_week_is_judged_by_its_own_limits_and_shortened_by_its_own_share(db, practice):
    """The weekly verdict and the allowed change: half done passes here; nothing done cuts by 30 percent."""
    _report(db, practice, 1)
    review = _report(db, practice, 7, "dropped", sleep="bad", stress="high")

    assert (review.light, review.reasons) == ("yellow", ["little_done"])  # "tired" is not a reason it knows
    assert review.cut_percent == 30


def test_a_kind_that_may_not_shorten_only_judges(db, runner, monkeypatch):  # noqa: F811
    """Allowed changes: the verdict stays, the plan is left alone."""
    gentle = CoachDefinition(kind="gentle", label="Gentle", can_shorten=False)
    monkeypatch.setitem(coach_definitions.DEFINITIONS, "gentle", gentle)
    coach = coach_service.create(db, runner.id, {**weekly_values(), "kind": "gentle"}, now=at(1, "08:00"))

    _report(db, coach, 1)
    review = _report(db, coach, 7, "dropped", sleep="medium", stress="medium")

    assert (review.light, review.cut_percent, review.cut_status) == ("yellow", 0, "none")
    assert coach_service.target_changes(db, coach, since=date(2027, 3, 8)) == []
    assert coach_status.get_info(db, coach, at(7, "21:00")).definition.can_shorten is False


def test_a_watch_counts_only_where_the_definition_names_sports(db, practice):
    """What a coach may take from a watch is part of its definition, too."""
    assert coach_watch.can_use(db, practice) is False
    with pytest.raises(CoachError, match="takes nothing from a watch"):
        coach_watch.use(db, practice, ["running"])


def test_a_kind_this_version_no_longer_knows_falls_back_to_training(db, practice, monkeypatch):
    """A coach must never stop working because its definition went away."""
    monkeypatch.delitem(coach_definitions.DEFINITIONS, "practice")

    assert coach_definitions.of(practice) is coach_definitions.TRAINING
