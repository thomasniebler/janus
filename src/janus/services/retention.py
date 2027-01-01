"""Lets old records leave: the event log and the details of finished runs.

Nothing here touches what the user wrote or what Janus remembers: conversations, memory, mail, tasks and
artifacts stay for good. What leaves is bookkeeping that only grows: ``events`` rows, ``runtime_triggers`` rows
in a final state together with their ``plan_runtime_states``, and the lines of run transcripts. A limit of ``0``
days keeps that kind forever.

A run row also carries the idempotency key that keeps its occurrence from being queued twice. That matters for
days, not for months, so the shortest limit a run can have is :data:`MIN_RUN_DAYS`.

The scheduler tick calls :func:`prune_due` on every poll; it does work at most once per :data:`INTERVAL`, in
batches, so a large backlog after an upgrade never holds a long write transaction.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from janus import config, models
from janus.services import run_transcript
from janus.time_utils import utcnow

logger = logging.getLogger("janus")

#: How often a pass runs.
INTERVAL = timedelta(hours=1)
#: Rows deleted per statement.
BATCH = 500
#: Batches per kind and pass; the rest waits for the next pass.
MAX_BATCHES = 20
#: A run keeps its row at least this long, whatever the setting says.
MIN_RUN_DAYS = 30

#: States a run never leaves.
FINAL_RUN_STATES = (
    models.RuntimeTriggerStatus.COMPLETED.value,
    models.RuntimeTriggerStatus.EXHAUSTED.value,
    models.RuntimeTriggerStatus.CANCELLED.value,
)

_lock = threading.Lock()
_last_pass: datetime | None = None


@dataclass(frozen=True)
class Pruned:
    """What one pass removed."""

    events: int = 0
    runs: int = 0

    @property
    def total(self) -> int:
        """Rows removed in all."""
        return self.events + self.runs


def _prune_events(db: Session, before: datetime) -> int:
    removed = 0
    for _ in range(MAX_BATCHES):
        ids = db.scalars(select(models.Event.id).where(models.Event.timestamp < before).limit(BATCH)).all()
        if not ids:
            break
        db.execute(delete(models.Event).where(models.Event.id.in_(ids)))
        db.commit()
        removed += len(ids)
    return removed


def _prune_runs(db: Session, before: datetime) -> int:
    run = models.RuntimeTrigger
    removed = 0
    for _ in range(MAX_BATCHES):
        rows = db.execute(
            select(run.id, run.user_id, run.task_id)
            .where(run.status.in_(FINAL_RUN_STATES), run.updated_at < before)
            .limit(BATCH)
        ).all()
        if not rows:
            break
        db.execute(delete(run).where(run.id.in_([row.id for row in rows])))
        db.flush()
        # A task id can be shared by the runs of one task; its plan state leaves with the last of them.
        task_ids = {row.task_id for row in rows}
        still_used = set(db.scalars(select(run.task_id).where(run.task_id.in_(task_ids))).all())
        gone = task_ids - still_used
        if gone:
            db.execute(delete(models.PlanRuntimeState).where(models.PlanRuntimeState.task_id.in_(gone)))
        db.commit()
        removed += len(rows)
    return removed


def prune(db: Session, now: datetime | None = None) -> Pruned:
    """Remove what is older than its limit; returns the counts."""
    now = now or utcnow()
    settings = config.settings
    events = runs = 0
    if settings.retention_event_log_days > 0:
        events = _prune_events(db, now - timedelta(days=settings.retention_event_log_days))
    if settings.retention_run_days > 0:
        before = now - timedelta(days=max(settings.retention_run_days, MIN_RUN_DAYS))
        runs = _prune_runs(db, before)
        # By their own age: background steps have transcripts, too, and their rows stay.
        for _ in range(MAX_BATCHES):
            if run_transcript.prune(db, before, BATCH) < BATCH:
                break
    return Pruned(events=events, runs=runs)


def prune_due(session_factory, now: datetime | None = None) -> Pruned | None:
    """Run :func:`prune` when the last pass is at least :data:`INTERVAL` ago; ``None`` when it is not due."""
    global _last_pass  # noqa: PLW0603 - one timestamp per process
    moment = now or utcnow()
    with _lock:
        if _last_pass is not None and moment - _last_pass < INTERVAL:
            return None
        _last_pass = moment
    with session_factory() as db:
        pruned = prune(db, moment)
    if pruned.total:
        logger.info("Retention removed %s event log rows and %s finished runs", pruned.events, pruned.runs)
    return pruned


def reset_schedule() -> None:
    """Forget when the last pass ran (tests)."""
    global _last_pass  # noqa: PLW0603
    with _lock:
        _last_pass = None
