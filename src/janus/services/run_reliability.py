"""How well unattended work carries itself: follow-ups Janus set for itself, and runs that were interrupted.

Read from the durable run rows alone (``runtime_triggers``), for the Stats page.

- A **follow-up** is a run another run scheduled (``parent_trigger_id``).
- A run was **interrupted** when it needed more than one attempt (a failure or a worker that died, see
  ``retry_policy``) or was queued again by hand. It **recovered** when it completed after that, and was
  **given up** when it ended ``exhausted``. A run given up on at its first attempt was not interrupted: nothing
  could have resumed it.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import models

_STATUS = models.RuntimeTriggerStatus
_DONE = _STATUS.COMPLETED.value
_GIVEN_UP = {_STATUS.EXHAUSTED.value}
_STOPPED = {_STATUS.CANCELLED.value}


def _outcome(status: str) -> str:
    if status == _DONE:
        return "completed"
    if status in _GIVEN_UP:
        return "given_up"
    return "cancelled" if status in _STOPPED else "pending"


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def summary(db: Session, user_id: int, start: datetime, end: datetime) -> dict[str, Any]:
    """Follow-ups and interrupted runs among the user's runs created in ``[start, end)`` (naive UTC), without trials."""
    runs = models.RuntimeTrigger
    rows = db.execute(
        select(runs.status, runs.parent_trigger_id, runs.attempt_count, runs.manual_retries).where(
            runs.user_id == user_id, runs.created_at >= start, runs.created_at < end, runs.dry_run.is_(False)
        )
    ).all()
    follow_ups: Counter[str] = Counter()
    interrupted: Counter[str] = Counter()
    by_hand = 0
    for status, parent, attempts, manual_retries in rows:
        outcome = _outcome(status)
        if parent is not None:
            follow_ups[outcome] += 1
        if attempts > 1 or manual_retries > 0:
            interrupted[outcome] += 1
            by_hand += 1 if manual_retries > 0 else 0
    return {
        "follow_ups": {
            "scheduled": sum(follow_ups.values()),
            "completed": follow_ups["completed"],
            "given_up": follow_ups["given_up"],
            "cancelled": follow_ups["cancelled"],
            "pending": follow_ups["pending"],
            # Of the follow-ups that ended by themselves (not cancelled, not still waiting).
            "completion_rate": _rate(follow_ups["completed"], follow_ups["completed"] + follow_ups["given_up"]),
        },
        "interrupted": {
            "runs": sum(interrupted.values()),
            "recovered": interrupted["completed"],
            "given_up": interrupted["given_up"],
            "cancelled": interrupted["cancelled"],
            "pending": interrupted["pending"],
            "retried_by_hand": by_hand,
            "recovery_rate": _rate(interrupted["completed"], interrupted["completed"] + interrupted["given_up"]),
        },
    }


__all__ = ["summary"]
