"""Trying a run that was given up on once more, at the user's request.

The same row is queued again with a fresh attempt budget, so its idempotency key still keeps the scheduler from
queueing the occurrence twice. Like every retry it starts from scratch: tools the earlier attempts ran can run again.
"""

from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.orm import Session

from janus import models, trigger_approval
from janus.trigger_service import MAX_ACTIVE_TRIGGERS_PER_OWNER, count_active_triggers, get_owned_trigger


class RetryRefusedError(Exception):
    """The run cannot be tried again; the message says why."""


def retry_run(db: Session, owner_id: int, trigger_id: str) -> models.RuntimeTrigger | None:
    """Queue one of the owner's exhausted runs again (commits); ``None`` when the owner has no such run."""
    record = get_owned_trigger(db, owner_id, trigger_id)
    if record is None:
        return None
    if record.status != models.RuntimeTriggerStatus.EXHAUSTED.value:
        raise RetryRefusedError("only a run that was given up on can be tried again")
    if record.definition_id is not None:
        definition = db.get(models.TriggerDefinition, record.definition_id)
        if definition is None or definition.user_id != owner_id:
            raise RetryRefusedError("the automation of this run no longer exists")
        if not definition.enabled or not trigger_approval.is_runnable(definition):
            raise RetryRefusedError("the automation of this run is switched off")
    if count_active_triggers(db, owner_id) >= MAX_ACTIVE_TRIGGERS_PER_OWNER:
        raise RetryRefusedError("too many runs are waiting already")
    runs = models.RuntimeTrigger
    changed = db.execute(
        update(runs)
        .where(runs.id == record.id, runs.status == models.RuntimeTriggerStatus.EXHAUSTED.value)
        .values(
            status=models.RuntimeTriggerStatus.QUEUED.value,
            attempt_count=0,
            claim_token=None,
            next_attempt_at=None,
            completed_at=None,
            last_error=None,
            ended_reason=None,
            manual_retries=runs.manual_retries + 1,
        )
    ).rowcount
    db.commit()
    if not changed:
        raise RetryRefusedError("only a run that was given up on can be tried again")
    db.refresh(record)
    return record


__all__ = ["RetryRefusedError", "retry_run"]
