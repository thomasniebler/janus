"""Which lifecycle states of a run still need attention, and how many such runs one owner may have."""

from __future__ import annotations

from janus import models

#: Lifecycle states that still consume scheduler/worker attention. A trigger in
#: one of these states can still be claimed and executed (or retried, or
#: resumed once what it waits for has finished), so they are the states the
#: per-owner backlog cap counts.
ACTIVE_TRIGGER_STATUSES: tuple[str, ...] = (
    models.RuntimeTriggerStatus.QUEUED.value,
    models.RuntimeTriggerStatus.RUNNING.value,
    models.RuntimeTriggerStatus.WAITING.value,
    models.RuntimeTriggerStatus.FAILED.value,
)

#: States a trigger may be cancelled from. A ``RUNNING`` trigger holds a live
#: claim token owned by a worker, so cancelling it would race that worker's
#: completion; terminal states (completed/exhausted/cancelled) are immutable.
#: A ``WAITING`` run holds no claim; cancelling it means it is never resumed.
CANCELLABLE_TRIGGER_STATUSES: tuple[str, ...] = (
    models.RuntimeTriggerStatus.QUEUED.value,
    models.RuntimeTriggerStatus.WAITING.value,
    models.RuntimeTriggerStatus.FAILED.value,
)

#: Runaway self-scheduling safeguard (JAN-184). Agent-authored triggers are
#: created by a model, so an unbounded backlog is a plausible failure mode even
#: without chained automation. Any caller that lets a model create triggers must
#: enforce this cap; the durable store itself stays policy-free.
MAX_ACTIVE_TRIGGERS_PER_OWNER = 25

__all__ = ["ACTIVE_TRIGGER_STATUSES", "CANCELLABLE_TRIGGER_STATUSES", "MAX_ACTIVE_TRIGGERS_PER_OWNER"]
