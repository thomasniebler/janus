"""What leaves with age: the event log and finished runs (services/retention.py)."""

from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest

from janus import config, models
from janus.services import retention

NOW = datetime(2027, 1, 1, 12, 0)


@pytest.fixture(autouse=True)
def _fresh_schedule():
    retention.reset_schedule()
    yield
    retention.reset_schedule()


def _event(db, age_days):
    db.add(models.Event(timestamp=NOW - timedelta(days=age_days), source="t", message=f"{age_days} days old"))


def _run(db, key, status, age_days, task_id=None, user_id=1):
    moment = NOW - timedelta(days=age_days)
    db.add(
        models.RuntimeTrigger(
            user_id=user_id,
            trigger_id=key,
            idempotency_key=key,
            task_id=task_id or f"task-{key}",
            kind="schedule",
            source="test",
            payload={"objective": "x"},
            status=status,
            created_at=moment,
            updated_at=moment,
        )
    )


def _plan_state(db, task_id, user_id):
    db.add(models.PlanRuntimeState(user_id=user_id, task_id=task_id, node="done", state={}))


def _user(db):
    user = models.User(username="owner", hashed_password="x")
    db.add(user)
    db.commit()
    return user


def test_old_event_log_rows_leave_and_newer_ones_stay(db):
    """The event log keeps its limit."""
    _event(db, 91)
    _event(db, 89)
    db.commit()

    pruned = retention.prune(db, NOW)

    assert pruned.events == 1
    assert [row.message for row in db.query(models.Event)] == ["89 days old"]


def test_only_finished_runs_leave_and_a_plan_state_goes_with_its_last_run(db):
    """A run that can still go on is never removed, however old; plan state follows the task's last run."""
    user = _user(db)
    _run(db, "done-old", "completed", 200, user_id=user.id)
    _run(db, "cancelled-old", "cancelled", 200, user_id=user.id)
    _run(db, "exhausted-old", "exhausted", 200, user_id=user.id)
    _run(db, "waiting-old", "waiting", 200, user_id=user.id)
    _run(db, "queued-old", "queued", 200, user_id=user.id)
    _run(db, "retrying-old", "failed", 200, user_id=user.id)
    _run(db, "done-new", "completed", 10, user_id=user.id)
    _run(db, "shared-old", "completed", 200, task_id="shared", user_id=user.id)
    _run(db, "shared-new", "completed", 10, task_id="shared", user_id=user.id)
    _plan_state(db, "task-done-old", user.id)
    _plan_state(db, "task-done-new", user.id)
    _plan_state(db, "shared", user.id)
    db.commit()

    pruned = retention.prune(db, NOW)

    assert pruned.runs == 4
    assert {row.trigger_id for row in db.query(models.RuntimeTrigger)} == {
        "waiting-old",
        "queued-old",
        "retrying-old",
        "done-new",
        "shared-new",
    }
    assert {row.task_id for row in db.query(models.PlanRuntimeState)} == {"task-done-new", "shared"}


def test_zero_keeps_a_kind_forever_and_runs_keep_at_least_thirty_days(db, monkeypatch):
    """`0` switches a limit off; a run limit below the floor is raised to it."""
    user = _user(db)
    _event(db, 4000)
    _run(db, "old", "completed", 4000, user_id=user.id)
    _run(db, "three-weeks", "completed", 21, user_id=user.id)
    db.commit()

    monkeypatch.setattr(config.settings, "retention_event_log_days", 0)
    monkeypatch.setattr(config.settings, "retention_run_days", 0)
    assert retention.prune(db, NOW).total == 0

    monkeypatch.setattr(config.settings, "retention_run_days", 1)
    assert retention.prune(db, NOW).runs == 1
    assert [row.trigger_id for row in db.query(models.RuntimeTrigger)] == ["three-weeks"]


def test_a_backlog_leaves_in_batches(db, monkeypatch):
    """One pass removes a bounded number of rows; the next pass takes the rest."""
    monkeypatch.setattr(retention, "BATCH", 2)
    monkeypatch.setattr(retention, "MAX_BATCHES", 2)
    for _ in range(5):
        _event(db, 100)
    db.commit()

    assert retention.prune(db, NOW).events == 4
    assert retention.prune(db, NOW).events == 1


def test_a_pass_runs_at_most_once_an_hour(db):
    """The scheduler calls on every poll; the work happens once per interval."""

    @contextmanager
    def factory():
        yield db

    _event(db, 100)
    db.commit()

    assert retention.prune_due(factory, NOW).events == 1
    _event(db, 100)
    db.commit()
    assert retention.prune_due(factory, NOW + timedelta(minutes=59)) is None
    assert retention.prune_due(factory, NOW + timedelta(minutes=61)).events == 1
