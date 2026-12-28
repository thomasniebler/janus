"""Where an A2A peer's question meets the agent runtime: what may be shared, and starting the task.

Kept out of ``services`` because it needs the tool registry and the delegation runtime, which services
must not import. The credentials and records are in :mod:`janus.services.a2a_peer_service`.
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from janus import llm_service, models, tool_policy
from janus.capability_profile import unavailable_tool_ids, user_connected_capabilities
from janus.delegation_runtime import dispatch_delegation
from janus.services import a2a_peer_service as peers


def shareable_tools() -> dict[str, str]:
    """Return ``{tool id: display name}`` of the tools a peer may be allowed: read-only, never locked."""
    from janus.agent_tools import DEFAULT_TOOL_REGISTRY  # lazy: agent_tools imports every toolbox

    entries = DEFAULT_TOOL_REGISTRY.entries()
    ids = tool_policy.delegable_tool_ids(frozenset(entry.id for entry in entries), entries)
    return {entry.id: entry.display_name for entry in entries if entry.id in ids}


def unavailable_tools(db: Session, user: models.User) -> frozenset[str]:
    """Return the ids of Google and Microsoft tools that ``user`` has no connected account for."""
    from janus.agent_tools import DEFAULT_TOOL_REGISTRY  # lazy: agent_tools imports every toolbox

    return unavailable_tool_ids(db, user, DEFAULT_TOOL_REGISTRY.entries(), user_connected_capabilities(db, user))


def start_task(
    db: Session, peer: models.A2APeer, question: str, *, remote_id: str | None = None
) -> models.RuntimeDelegation:
    """Queue a peer's question as a read-only delegated task of its owner and hand it to the worker pool."""
    choice = llm_service.model_choice_from_settings(db, "chat")
    record = peers.queue_question(
        db, peer, question, llm_provider=choice.provider, llm_model=choice.model, remote_id=remote_id
    )
    dispatch_delegation(sessionmaker(bind=db.get_bind(), autocommit=False, autoflush=False), record.id)
    return record


__all__ = ["shareable_tools", "start_task", "unavailable_tools"]
