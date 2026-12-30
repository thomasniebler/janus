"""Taking a run that is not running out of the queue, for the user's Delete and for Janus's own tool.

The row stays, cancelled: its idempotency key keeps the scheduler from queueing the same occurrence again.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus.trigger_definition_service import get_owned_definition, is_agent_follow_up, update_definition
from janus.trigger_service import cancel_owned_trigger, get_owned_trigger


def cancel_run(db: Session, owner_id: int, trigger_id: str) -> bool:
    """Cancel one of the owner's runs that is not running; a follow-up's definition ends with its only run."""
    if not cancel_owned_trigger(db, owner_id, trigger_id):
        return False
    record = get_owned_trigger(db, owner_id, trigger_id)
    if record is not None and record.definition_id is not None:
        definition = get_owned_definition(db, owner_id, record.definition_id)
        if is_agent_follow_up(definition) and definition.enabled:
            update_definition(db, definition, enabled=False)
    return True


__all__ = ["cancel_run"]
