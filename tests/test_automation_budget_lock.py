"""The daily-limit check before a run must not keep the database to itself (on a database file)."""

import pytest
from test_automation_costs import _automation, _Model, _scheduled_run, _work
from test_automation_costs import user as user  # noqa: PLC0414  (fixture)

from janus import models

# Before every other fixture: they then open the database file instead of the shared in-memory connection,
# on which no lock ever shows.
pytestmark = pytest.mark.usefixtures("file_database")


def test_the_limit_check_of_a_first_run_leaves_the_database_free_for_the_runs_tools(
    db, testing_session_local, user, monkeypatch
):
    """A row written by the check would lock out every tool that writes, for the whole run."""
    monkeypatch.setattr("janus.database.SessionLocal", testing_session_local)  # ``llm_usage`` opens its own session
    automation = _automation(db, user, kind="schedule", schedule={"type": "interval", "minutes": 60})
    record = _scheduled_run(db, automation, "first")
    assert db.query(models.AutomationBudget).count() == 0
    db.commit()

    _work(testing_session_local, _Model(write=True))

    db.refresh(record)
    assert record.status == "completed", record.last_error
    assert [task.title for task in db.query(models.PlannerTask).all()] == ["Call the bank"]
    assert db.query(models.AutomationBudget).count() == 0
