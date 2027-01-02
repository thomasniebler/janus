"""Taking back what a chat tool call just did: task created, event changed, mail filed, fact remembered.

A tool that can be undone calls :func:`offer` after it succeeded, with what its inverse needs. The offer is tied to
the call's id (the one its tool events carry), which the chat sets while the tool runs (``tool_call_scope``); a
run without the user sets none, so nothing is offered there. For :data:`WINDOW` the tool line shows an Undo button;
:func:`undo` runs the inverse once (the inverses are in ``tool_undo_inverses``), and the conversation's model hears of
it with the next message (:func:`with_outcomes`).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

from janus import models
from janus.services import tool_call_scope
from janus.time_utils import to_naive_utc, utcnow

#: How long a call can be undone.
WINDOW = timedelta(minutes=10)

TASK_CREATED = "task_created"
EVENT_CHANGED = "event_changed"
MAIL_FILED = "mail_filed"
FACT_REMEMBERED = "fact_remembered"


class UnknownUndoError(LookupError):
    """The user has no such call to undo."""


class UndoClosedError(ValueError):
    """The call was undone already, or its time is up."""


class UndoFailedError(RuntimeError):
    """The inverse could not run; the call stays as it is and can be tried again."""


def _now() -> datetime:
    now = to_naive_utc(utcnow())
    assert now is not None
    return now


def wanted() -> bool:
    """Whether a chat tool call is running, so reading the state from before it is worth it."""
    return tool_call_scope.current() is not None


def offer(
    bind: Engine | Connection,
    user_id: int,
    tool_name: str,
    kind: str,
    payload: dict[str, Any],
    *,
    conversation_id: int | None = None,
) -> None:
    """Keep what the running call's inverse needs; nothing outside a chat call.

    Writes through a session of its own, as the tools of one reply never share one.
    """
    call_id = tool_call_scope.current()
    if call_id is None:
        return
    with Session(bind=bind) as db:
        row = models.ToolUndo
        db.query(row).filter(row.call_id == call_id).delete(synchronize_session=False)
        now = _now()
        db.add(
            row(
                user_id=user_id,
                conversation_id=conversation_id,
                call_id=call_id,
                tool_name=tool_name,
                kind=kind,
                payload=payload,
                created_at=now,
                expires_at=now + WINDOW,
            )
        )
        db.commit()


def open_for(db: Session, user_id: int) -> list[models.ToolUndo]:
    """The user's calls that can still be undone, newest first."""
    row = models.ToolUndo
    return (
        db.query(row)
        .filter(row.user_id == user_id, row.undone_at.is_(None), row.expires_at > _now())
        .order_by(row.id.desc())
        .all()
    )


Inverse = Callable[[Session, models.User, dict[str, Any]], None]


def undo(db: Session, user: models.User, call_id: str, inverses: dict[str, Inverse]) -> models.ToolUndo:
    """Run the inverse of the user's call once; ``inverses`` is ``tool_undo_inverses.INVERSES``.

    Raises:
        UnknownUndoError: The user has no such call.
        UndoClosedError: It was undone already, or its time is up.
        UndoFailedError: The inverse failed; the call can be tried again while its time lasts.
    """
    table = models.ToolUndo
    mine = db.query(table).filter(table.call_id == call_id, table.user_id == user.id)
    row = mine.first()
    if row is None:
        raise UnknownUndoError(call_id)
    now = _now()
    # One statement decides who undoes: a second press, or a second tab, finds the call closed.
    claimed = mine.filter(table.undone_at.is_(None), table.expires_at > now).update(
        {table.undone_at: now}, synchronize_session=False
    )
    db.commit()
    if not claimed:
        raise UndoClosedError(call_id)
    kind, payload = str(row.kind), dict(row.payload)
    try:
        inverses[kind](db, user, payload)
    except UndoFailedError:
        db.rollback()
        mine.update({table.undone_at: None}, synchronize_session=False)
        db.commit()
        raise
    db.refresh(row)
    return row


def with_outcomes(db: Session, conversation_id: int, message: str) -> str:
    """The model's copy of a chat ``message``, after a note on the calls the user undid since (told once)."""
    table = models.ToolUndo
    rows = (
        db.query(table)
        .filter(table.conversation_id == conversation_id, table.undone_at.is_not(None), table.told.is_(False))
        .order_by(table.id)
        .all()
    )
    if not rows:
        return message
    names = ", ".join(f"{row.tool_name} ({_SAYS[str(row.kind)]})" for row in rows)
    for row in rows:
        row.told = True
    db.commit()
    return (
        f"(The user pressed Undo on these calls of yours: {names}. They are taken back. Do not repeat them unless"
        f" the user asks.)\n\n{message}"
    )


_SAYS = {
    TASK_CREATED: "the task is deleted",
    EVENT_CHANGED: "the event is as it was before",
    MAIL_FILED: "the mail has its old label, and the rule learned from it is gone",
    FACT_REMEMBERED: "the fact is forgotten",
}


def delete_for_conversation(db: Session, conversation_id: int) -> None:
    """The conversation is deleted (no commit)."""
    table = models.ToolUndo
    db.query(table).filter(table.conversation_id == conversation_id).delete(synchronize_session=False)


def delete_all_for_user(db: Session, user_id: int) -> None:
    """The user is deleted (no commit)."""
    db.query(models.ToolUndo).filter(models.ToolUndo.user_id == user_id).delete(synchronize_session=False)
