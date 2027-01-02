"""Deleting a user with everything that is theirs."""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import models
from janus.coaches import service as coach_service
from janus.services import (
    artifacts,
    automation_budget,
    character_state_service,
    chat_approvals,
    device_access,
    janus_notes,
    login_codes,
    notification_gate,
    push_preferences,
    run_transcript,
    skill_proposer,
    telegram_service,
    tool_undo,
    topic_notes,
    vacation_service,
    watch_service,
    webhook_service,
)
from janus.services.a2a_service import A2AService

_OWNING_SERVICES = (
    webhook_service,
    telegram_service,
    skill_proposer,
    vacation_service,
    janus_notes,
    coach_service,
    artifacts,
    chat_approvals,
    tool_undo,
    topic_notes,
    push_preferences,
    notification_gate,
    automation_budget,
    watch_service,
    run_transcript,
    login_codes,
)


def delete_user(db: Session, user: models.User) -> None:
    """Delete ``user`` and what they own, and commit.

    SQLite enforces no foreign key and may reuse the id, so nothing may pass to a later user (a leftover device token
    would even authenticate): event-log rows become system rows (JAN-272), everything else that is owned goes.
    """
    watch_service.unregister(db, user.id)  # First: no write lock may wait for Polar.
    db.query(models.Event).filter(models.Event.user_id == user.id).update({models.Event.user_id: None})
    character_state_service.delete_for_user(db, user.id)
    device_access.delete_all(db, user.id)
    A2AService(db).delete_all_for_user(user.id)
    for service in _OWNING_SERVICES:
        service.delete_all_for_user(db, user.id)
    db.delete(user)
    db.commit()
