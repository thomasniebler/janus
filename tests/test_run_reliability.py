"""Stats on follow-ups Janus set for itself and on runs that were interrupted."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from janus import models
from janus.services import run_reliability
from janus.services.stats_service import StatsService
from janus.time_utils import utcnow

START = datetime(2026, 6, 1)
END = datetime(2026, 7, 1)


@pytest.fixture
def user(db) -> models.User:
    """An owner."""
    record = models.User(username="reliability-owner", hashed_password="x", is_admin=False)
    db.add(record)
    db.commit()
    return record


def _run(db, user_id: int, key: str, status: str, *, created_at: datetime = datetime(2026, 6, 10), **values) -> None:
    db.add(
        models.RuntimeTrigger(
            trigger_id=f"t-{user_id}-{key}",
            idempotency_key=key,
            task_id=f"task-{key}",
            kind="scheduled",
            source="test",
            payload={},
            status=status,
            user_id=user_id,
            created_at=created_at,
            **{"attempt_count": 1, **values},
        )
    )
    db.commit()


def test_follow_ups_and_interrupted_runs_are_counted_by_how_they_ended(db, user):
    """Only runs another run scheduled are follow-ups; only runs that needed a second go were interrupted."""
    _run(db, user.id, "plain", "completed")
    _run(db, user.id, "f-done", "completed", parent_trigger_id="t-parent")
    _run(db, user.id, "f-done-late", "completed", parent_trigger_id="t-parent", attempt_count=2)
    _run(db, user.id, "f-lost", "exhausted", parent_trigger_id="t-parent", attempt_count=3)
    _run(db, user.id, "f-cancelled", "cancelled", parent_trigger_id="t-parent")
    _run(db, user.id, "f-waiting", "queued", parent_trigger_id="t-parent", attempt_count=0)
    _run(db, user.id, "denied", "exhausted")  # given up at the first attempt: never interrupted
    _run(db, user.id, "retrying", "failed", attempt_count=2)
    _run(db, user.id, "by-hand", "completed", manual_retries=1)

    result = run_reliability.summary(db, user.id, START, END)

    assert result["follow_ups"] == {
        "scheduled": 5,
        "completed": 2,
        "given_up": 1,
        "cancelled": 1,
        "pending": 1,
        "completion_rate": 0.6667,
    }
    assert result["interrupted"] == {
        "runs": 4,
        "recovered": 2,
        "given_up": 1,
        "cancelled": 0,
        "pending": 1,
        "retried_by_hand": 1,
        "recovery_rate": 0.6667,
    }


def test_trials_other_users_and_other_months_are_left_out(db, user):
    """The numbers are the owner's real runs in the range."""
    other = models.User(username="reliability-other", hashed_password="x", is_admin=False)
    db.add(other)
    db.commit()
    _run(db, other.id, "theirs", "completed", parent_trigger_id="t-x", attempt_count=2)
    _run(db, user.id, "trial", "completed", parent_trigger_id="t-x", attempt_count=2, dry_run=True)
    _run(db, user.id, "old", "completed", parent_trigger_id="t-x", attempt_count=2, created_at=datetime(2026, 5, 31))

    result = run_reliability.summary(db, user.id, START, END)

    assert result["follow_ups"]["scheduled"] == 0
    assert result["interrupted"]["runs"] == 0
    assert result["follow_ups"]["completion_rate"] is None
    assert result["interrupted"]["recovery_rate"] is None


def test_the_stats_summary_carries_the_numbers(db, user):
    """``/api/stats`` shows them with the other run statistics."""
    now = utcnow().replace(tzinfo=None)
    _run(db, user.id, "f", "completed", parent_trigger_id="t-p", attempt_count=2, created_at=now - timedelta(hours=1))

    triggers = StatsService(db).summary(user.id, days=7)["triggers"]

    assert triggers["follow_ups"]["completed"] == 1
    assert triggers["interrupted"]["recovered"] == 1
    assert triggers["interrupted"]["recovery_rate"] == 1.0
