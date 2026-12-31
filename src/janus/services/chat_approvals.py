"""Tool calls that wait for the user's Approve / Deny, kept until they answer.

A call that asks (``services/tool_approval.py``) is stored with its exact arguments before its card shows. While its
reply waits, the answer goes to that reply. Once the reply went on without one (the reply's own wait ended, the
session closed, Janus restarted), the row still waits: ``parked_approvals.py`` then runs the call when the
user approves it, and the conversation hears of the outcome in a turn of its own (:func:`with_outcomes`).

An answer counts once: whoever moves the row away from ``waiting`` first (:func:`claim`, :func:`start`) acts on it.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from janus import database, models, prompt_injection, security
from janus.services.tool_call_events import (
    APPROVAL_ARG_STRING_MAX_CHARS,
    APPROVAL_ARGS_MAX_CHARS,
    PHASE_BLOCKED,
    RESULT_PREVIEW_MAX_CHARS,
    classify_result,
    history_output,
    preview_args,
    truncate_text,
)

logger = logging.getLogger("janus")

WAITING = "waiting"
#: Approved after its reply went on; the tool works on it.
RUNNING = "running"
RAN = "ran"
DENIED = "denied"
_SETTLED = (RAN, DENIED)

#: How much of a call's arguments the note about its outcome repeats, to tell two calls of one tool apart.
_NOTE_ARGS_CHARS = 500
_DECLINED = "the user declined it. Nothing was changed; do not ask for the same again."


@dataclass(frozen=True)
class Asked:
    """A stored request."""

    id: int
    #: The conversation already waits for the answer to exactly this call.
    is_repeat: bool = False


#: Turns whatever a tool takes (dates, models) into JSON values.
_ANY: TypeAdapter[Any] = TypeAdapter(Any)


def _exact_json(args: dict[str, Any], *, for_comparing: bool = False) -> str:
    """The arguments in the tool's own order, which is how the user reads them (a mail: to, subject, body)."""
    return json.dumps(_ANY.dump_python(args, mode="json"), ensure_ascii=False, sort_keys=for_comparing)


def args_of(row: models.ChatApproval) -> dict[str, Any]:
    """The call's exact arguments."""
    return json.loads(security.security_service.decrypt(str(row.args_encrypted)))


def shown_args(row: models.ChatApproval) -> Any:
    """The arguments as every approval card shows them: whole, with credentials redacted."""
    return preview_args(args_of(row), string_max=APPROVAL_ARG_STRING_MAX_CHARS, total_max=APPROVAL_ARGS_MAX_CHARS)[0]


def ask(user_id: int, conversation_id: int, card: dict[str, str], args: dict[str, Any]) -> Asked | None:
    """Store a call that is about to ask (worker threads); ``None`` when it cannot be kept.

    ``card`` holds the texts of its card and the names of the call. A call that cannot be kept still asks, but only
    for as long as its reply waits.
    """
    try:
        exact = _exact_json(args, for_comparing=True)
        with database.SessionLocal() as db:
            for row in waiting(db, user_id, conversation_id):
                if row.tool_name == card["tool_name"] and _exact_json(args_of(row), for_comparing=True) == exact:
                    return Asked(int(row.id), is_repeat=True)
            row = models.ChatApproval(
                user_id=user_id,
                conversation_id=conversation_id,
                args_encrypted=security.security_service.encrypt(_exact_json(args)),
                status=WAITING,
                **card,
            )
            db.add(row)
            db.commit()
            return Asked(int(row.id))
    except (TypeError, ValueError, SQLAlchemyError):
        logger.warning("Could not keep the approval request of %s", card.get("tool_name"), exc_info=True)
        return None


def claim(approval_id: int) -> bool:
    """Take a waiting request away, because its own reply acts on the answer; ``False`` when it no longer waited."""
    row = models.ChatApproval
    with database.SessionLocal() as db:
        taken = db.query(row).filter(row.id == approval_id, row.status == WAITING).delete(synchronize_session=False)
        db.commit()
        return bool(taken)


def start(db: Session, approval_id: int, status: str) -> bool:
    """Move a waiting request to ``RUNNING`` or ``DENIED``; ``False`` when someone else already answered it."""
    row = models.ChatApproval
    moved = (
        db.query(row)
        .filter(row.id == approval_id, row.status == WAITING)
        .update({row.status: status}, synchronize_session=False)
    )
    db.commit()
    return bool(moved)


def waiting(db: Session, user_id: int, conversation_id: int | None = None) -> list[models.ChatApproval]:
    """The user's waiting requests, oldest first."""
    row = models.ChatApproval
    query = db.query(row).filter(row.user_id == user_id, row.status == WAITING)
    if conversation_id is not None:
        query = query.filter(row.conversation_id == conversation_id)
    return query.order_by(row.id).all()


def waiting_conversations(db: Session, user_id: int) -> frozenset[int]:
    """The ids of the user's conversations that wait for an approval."""
    row = models.ChatApproval
    return frozenset(
        found
        for (found,) in db.query(row.conversation_id).filter(row.user_id == user_id, row.status == WAITING).distinct()
    )


def owned(db: Session, user_id: int, approval_id: int) -> models.ChatApproval | None:
    """The user's own request that still waits, or ``None``."""
    row = models.ChatApproval
    return db.query(row).filter(row.id == approval_id, row.user_id == user_id, row.status == WAITING).first()


def drop_waiting(db: Session, conversation_id: int) -> None:
    """The conversation is closed: nothing in it waits any more (no commit)."""
    row = models.ChatApproval
    db.query(row).filter(row.conversation_id == conversation_id, row.status == WAITING).delete(
        synchronize_session=False
    )


def delete_for_conversation(db: Session, conversation_id: int) -> None:
    """The conversation is deleted: its id may be given again (no commit)."""
    row = models.ChatApproval
    db.query(row).filter(row.conversation_id == conversation_id).delete(synchronize_session=False)


def delete_all_for_user(db: Session, user_id: int) -> None:
    """The user is deleted (no commit)."""
    db.query(models.ChatApproval).filter(models.ChatApproval.user_id == user_id).delete(synchronize_session=False)


def _settled(db: Session, conversation_id: int):
    row = models.ChatApproval
    return db.query(row).filter(row.conversation_id == conversation_id, row.status.in_(_SETTLED)).order_by(row.id)


def has_outcomes(db: Session, conversation_id: int) -> bool:
    """Whether the user answered something the conversation has not heard of."""
    return _settled(db, conversation_id).first() is not None


@dataclass(frozen=True)
class Outcomes:
    """What a turn hears of the user's answers."""

    #: The model's copy of the message, after the note.
    message: str
    #: The requests to :func:`tell` once the reply is stored.
    ids: tuple[int, ...] = ()
    #: Tool id, tool name and matched injection rules of the results that came from outside: untrusted reads.
    untrusted: tuple[tuple[str, str, tuple[str, ...]], ...] = ()


def with_outcomes(db: Session, conversation_id: int, message: str) -> Outcomes:
    """``message`` after a note on what the user answered since the conversation last heard of it."""
    rows = _settled(db, conversation_id).all()
    if not rows:
        return Outcomes(message)
    untrusted = []
    parts = [
        "(The user answered these requests of yours that waited for approval. What ran has run: do not do it again. "
        "Say in short what happened, and go on with what is left.)"
    ]
    for row in rows:
        args, _ = truncate_text(json.dumps(shown_args(row), ensure_ascii=False), _NOTE_ARGS_CHARS)
        call = prompt_injection.prepared_context_block(f"arguments of your {row.tool_name} call", args)
        if row.status == DENIED:
            parts.append(f"{call}\nOutcome: {_DECLINED}")
            continue
        result = str(row.result or "")
        if prompt_injection.is_spotlighted(result):
            rules = prompt_injection.scan_text(result).rules
            untrusted.append((str(row.tool_id), str(row.tool_name), rules))
        parts.append(f"{call}\nOutcome: approved. The tool answered:\n{result}")
    return Outcomes("\n\n".join([*parts, message]), tuple(int(row.id) for row in rows), tuple(untrusted))


def tell(db: Session, conversation_id: int, approval_ids: Iterable[int]) -> None:
    """The conversation heard of these outcomes: keep them on the stored calls, and drop the requests (no commit)."""
    for row in _settled(db, conversation_id).filter(models.ChatApproval.id.in_(list(approval_ids))).all():
        call = (
            db.query(models.ConversationToolCall)
            .join(models.ConversationMessage)
            .filter(
                models.ConversationMessage.conversation_id == conversation_id,
                models.ConversationToolCall.call_id == row.call_id,
            )
            .first()
        )
        if call is not None:
            was_denied = row.status == DENIED
            text = f"BLOCKED: {row.tool_name} was not run because {_DECLINED}" if was_denied else str(row.result or "")
            call.approval = "denied" if was_denied else "approved"
            call.phase = PHASE_BLOCKED if was_denied else classify_result(str(row.tool_name), text)
            call.result_preview, call.result_truncated = truncate_text(text, RESULT_PREVIEW_MAX_CHARS)
            call.model_output = history_output(text)
        db.delete(row)


__all__ = [
    "DENIED",
    "RAN",
    "RUNNING",
    "WAITING",
    "Asked",
    "Outcomes",
    "args_of",
    "ask",
    "claim",
    "delete_all_for_user",
    "delete_for_conversation",
    "drop_waiting",
    "has_outcomes",
    "owned",
    "shown_args",
    "start",
    "tell",
    "waiting",
    "waiting_conversations",
    "with_outcomes",
]
