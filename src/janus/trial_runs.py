"""Trying an automation: one run in which reading tools run and every other tool only records its call.

:func:`start` queues the trial; the flag is written in the insert that creates the run and read back from that row
by ``trigger_runtime``. See ``docs/docs/tech-spec/llm-agent-safety.md#trial-runs``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from janus import models
from janus import trigger_definition_service as definitions
from janus.trigger_approval import proposal_conflict
from janus.trigger_service import enqueue_trigger
from janus.triggers import TriggerKind

#: ``RuntimeTrigger.source`` of a trial.
SOURCE = "definition-trial"


def start(db: Session, definition: models.TriggerDefinition, *, now: datetime | None = None) -> models.RuntimeTrigger:
    """Queue a trial of one of the user's own automations.

    A built-in has steps of its own around the model (it prepares and delivers), so a trial of it would still
    act; a one-time follow-up runs exactly once. A trial does not count as the automation's last run.
    """
    if definitions.is_agent_follow_up(definition):
        raise definitions.TriggerDefinitionError("a one-time automation runs exactly once, at its scheduled time")
    if definition.builtin_key:
        raise definitions.TriggerDefinitionError("a built-in automation cannot be tried; only your own automations can")
    conflict = proposal_conflict(definition)
    if conflict is not None:
        raise definitions.TriggerDefinitionConflict(conflict)
    moment = now or datetime.now(UTC)
    envelope = definitions.build_definition_envelope(
        definition,
        occurrence_key=f"trial:{moment.isoformat()}",
        kind=TriggerKind.MANUAL,
        source=SOURCE,
        created_at=moment,
    )
    record, _duplicate = enqueue_trigger(db, envelope, definition_id=definition.id, dry_run=True)
    return record


__all__ = ["SOURCE", "start"]
