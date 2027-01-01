"""The buttons a Web Push notification carries, and the token that lets the device press one.

A notification for one open question carries its answers and Skip; one for a waiting tool call carries Deny.
``janus.push_actions`` applies a pressed button and says what the token is and why allowing is not offered.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from janus import models
from janus.security import security_service
from janus.services import chat_questions

PURPOSE = "push-action"
TOKEN_TTL = timedelta(hours=24)
#: A notification holds two or three buttons; a question with more answers is answered in the app.
MAX_ANSWERS = 2
TITLE_CHARS = 40

QUESTION, APPROVAL = "question", "chat_approval"
SKIP, DENY = "skip", "deny"
ANSWER_PREFIX = "answer-"
_GONE = "this notification can no longer be answered"


class PushActionError(Exception):
    """The button cannot be applied: the token is not valid (any more) or the item no longer waits."""


def _short(text: object) -> str:
    cleaned = " ".join(str(text).split())
    return cleaned if len(cleaned) <= TITLE_CHARS else cleaned[: TITLE_CHARS - 1] + "…"


def _buttons(db: Session, user_id: int, kind: str, item_id: int) -> list[dict[str, str]]:
    """The buttons one notice gets, most wanted first (a device shows as many as it has room for)."""
    if kind == APPROVAL:
        return [{"action": DENY, "title": "Deny"}]
    row = chat_questions.owned_question(db, user_id, item_id)
    options = (row.payload.get("options") or []) if row is not None and row.answered_at is None else []
    if not options or len(options) > MAX_ANSWERS:
        return []
    answers = [{"action": f"{ANSWER_PREFIX}{index}", "title": _short(option)} for index, option in enumerate(options)]
    return [*answers, {"action": SKIP, "title": "Skip"}]


def for_notice(db: Session, user_id: int, subscription_id: int, notice_key: str) -> dict[str, Any]:
    """What to add to a push payload for the notice ``kind:id``: ``actions`` and ``action_token``, or nothing."""
    kind, _, raw_id = notice_key.partition(":")
    if kind not in (QUESTION, APPROVAL) or not raw_id.isdigit():
        return {}
    buttons = _buttons(db, user_id, kind, int(raw_id))
    if not buttons:
        return {}
    token = security_service.create_access_token(
        {"purpose": PURPOSE, "uid": user_id, "device": subscription_id, "kind": kind, "item": int(raw_id)},
        expires_delta=TOKEN_TTL,
    )
    return {"actions": buttons, "action_token": token}


def claims(db: Session, token: str) -> tuple[int, str, int]:
    """The user, kind and item of a valid token whose device is still registered."""
    payload = security_service.decode_token(token) or {}
    user_id, device, kind, item = (payload.get(name) for name in ("uid", "device", "kind", "item"))
    if payload.get("purpose") != PURPOSE or kind not in (QUESTION, APPROVAL):
        raise PushActionError(_GONE)
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in (user_id, device, item)):
        raise PushActionError(_GONE)
    registered = (
        db.query(models.PushSubscription.id)
        .filter(models.PushSubscription.id == device, models.PushSubscription.user_id == user_id)
        .first()
    )
    if registered is None:
        raise PushActionError(_GONE)
    return int(user_id), str(kind), int(item)


__all__ = [
    "ANSWER_PREFIX",
    "APPROVAL",
    "DENY",
    "MAX_ANSWERS",
    "PURPOSE",
    "QUESTION",
    "SKIP",
    "TOKEN_TTL",
    "PushActionError",
    "claims",
    "for_notice",
]
