"""How each undoable tool call is taken back, and what the mail tools keep for it (``tool_undo`` is the ledger)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

# The planner services import each other and only load in this order: ``planner_service`` first.
from janus import models, planner_service  # noqa: F401
from janus.connectors.task_lists import TaskListError
from janus.services import task_sync
from janus.services.email_service import EmailService
from janus.services.google_calendar_service import GoogleCalendarWriteError, GoogleCalendarWriter
from janus.services.memory_service import MemoryService
from janus.services.tool_undo import (
    EVENT_CHANGED,
    FACT_REMEMBERED,
    MAIL_FILED,
    TASK_CREATED,
    Inverse,
    UndoFailedError,
)

_MAIL_FIELDS = ("reasoning", "is_read")
_RULE_FIELDS = ("name", "is_active", "order")


def _rules(db: Session, user_id: int) -> dict[int, dict[str, Any]]:
    rows = db.query(models.Rule).filter(models.Rule.user_id == user_id).all()
    return {
        int(rule.id): {
            **{name: getattr(rule, name) for name in _RULE_FIELDS},
            "priority": rule.priority.value if rule.priority else None,
        }
        for rule in rows
    }


def mail_before(db: Session, user: models.User, email_ids: list[int]) -> dict[str, Any]:
    """The labels of these mails and the user's rules, read before a relabel changes them."""
    mails = []
    service = EmailService(db)
    for email_id in email_ids:
        email = service.get_email_for_user(email_id, user.id)
        if email is None:
            continue
        confidence = email.classification_confidence
        mails.append(
            {
                "id": int(email.id),
                **{name: getattr(email, name) for name in _MAIL_FIELDS},
                "priority": email.priority.value if email.priority else None,
                "confidence": confidence.value if confidence else None,
                "corrected_at": email.corrected_at.isoformat() if email.corrected_at else None,
                "corrected_from": email.corrected_from.value if email.corrected_from else None,
            }
        )
    return {"mails": mails, "rules": _rules(db, user.id)}


def mail_filed(db: Session, user: models.User, before: dict[str, Any]) -> dict[str, Any] | None:
    """What a relabel's inverse needs, from :func:`mail_before` and the state now; ``None`` if nothing changed."""
    db.expire_all()
    rules_now = _rules(db, user.id)
    rules_before: dict[int, dict[str, Any]] = before["rules"]
    now = {mail["id"]: mail for mail in mail_before(db, user, [mail["id"] for mail in before["mails"]])["mails"]}
    changed = [mail for mail in before["mails"] if now.get(mail["id"], mail)["priority"] != mail["priority"]]
    if not changed:
        return None
    return {
        "mails": changed,
        "new_rules": sorted(set(rules_now) - set(rules_before)),
        "changed_rules": [
            {"id": rule_id, **state}
            for rule_id, state in rules_before.items()
            if rule_id in rules_now and rules_now[rule_id] != state
        ],
    }


# --- the inverses ----------------------------------------------------------------------------------------------


def _delete_task(db: Session, user: models.User, payload: dict[str, Any]) -> None:
    try:
        task_sync.delete_task(db, user.id, int(payload["task_id"]))  # a task that is gone already is undone
    except TaskListError as error:
        raise UndoFailedError(f"the task list refused: {error}") from error


def _restore_event(db: Session, user: models.User, payload: dict[str, Any]) -> None:
    try:
        GoogleCalendarWriter(db, user.id).restore(int(payload["event_id"]), payload["body"])
    except GoogleCalendarWriteError as error:
        raise UndoFailedError(str(error)) from error


def _refile_mail(db: Session, user: models.User, payload: dict[str, Any]) -> None:
    service = EmailService(db)
    for mail in payload["mails"]:
        email = service.get_email_for_user(int(mail["id"]), user.id)
        if email is None:
            continue
        for name in _MAIL_FIELDS:
            setattr(email, name, mail[name])
        email.priority = models.Priority(mail["priority"]) if mail["priority"] else None
        email.classification_confidence = models.ConfidenceLevel(mail["confidence"]) if mail["confidence"] else None
        email.corrected_at = datetime.fromisoformat(mail["corrected_at"]) if mail["corrected_at"] else None
        email.corrected_from = models.Priority(mail["corrected_from"]) if mail.get("corrected_from") else None
    own = db.query(models.Rule).filter(models.Rule.user_id == user.id)
    new_rules = [int(rule_id) for rule_id in payload["new_rules"]]
    if new_rules:
        # A clarification that named the rule keeps its record, without pointing at a rule that is gone.
        asked = models.EmailClarificationRequest
        db.query(asked).filter(asked.user_id == user.id, asked.applied_rule_id.in_(new_rules)).update(
            {asked.applied_rule_id: None}, synchronize_session=False
        )
        own.filter(models.Rule.id.in_(new_rules)).delete(synchronize_session=False)
    for state in payload["changed_rules"]:
        rule = own.filter(models.Rule.id == int(state["id"])).first()
        if rule is None:
            continue
        for name in _RULE_FIELDS:
            setattr(rule, name, state[name])
        rule.priority = models.Priority(state["priority"]) if state["priority"] else None
    db.commit()


def _forget_fact(db: Session, user: models.User, payload: dict[str, Any]) -> None:
    MemoryService(db).delete_fact(user_id=user.id, fact_id=int(payload["fact_id"]))


INVERSES: dict[str, Inverse] = {
    TASK_CREATED: _delete_task,
    EVENT_CHANGED: _restore_event,
    MAIL_FILED: _refile_mail,
    FACT_REMEMBERED: _forget_fact,
}
