"""The chat a run belongs to: where it was scheduled, else the one it opened, else the one its note went to."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import models


def chats_of_runs(
    db: Session, user_id: int, triggers: Sequence[models.RuntimeTrigger]
) -> dict[int, tuple[int, str | None]]:
    """The chat each run belongs to, as ``(id, title)`` by the run's row id.

    Where the run was scheduled, else the chat it opened, else the one its note was delivered in.
    """
    opened, noted = _chats_by_trigger(db, user_id, [trigger.trigger_id for trigger in triggers])
    wanted = {
        trigger.id: trigger.conversation_id or opened.get(trigger.trigger_id) or noted.get(trigger.trigger_id)
        for trigger in triggers
    }
    titles = chat_titles(db, user_id, wanted.values())
    return {row_id: (chat, titles[chat]) for row_id, chat in wanted.items() if chat in titles}


def _chats_by_trigger(db: Session, user_id: int, trigger_ids: list[str]) -> tuple[dict[str, int], dict[str, int]]:
    """The chats these runs opened, and the chats their notes were delivered in, by trigger id."""
    chat, note = models.Conversation, models.JanusNote
    opened = db.execute(
        select(chat.origin_trigger_id, chat.id).where(chat.user_id == user_id, chat.origin_trigger_id.in_(trigger_ids))
    )
    noted = db.execute(
        select(note.trigger_id, note.conversation_id).where(
            note.user_id == user_id, note.trigger_id.in_(trigger_ids), note.conversation_id.is_not(None)
        )
    )
    return {key: value for key, value in opened}, {key: value for key, value in noted}


def chat_titles(db: Session, user_id: int, conversation_ids: Iterable[int | None]) -> dict[int, str | None]:
    """The titles of those of the given chats that exist and are the owner's."""
    wanted = {conversation_id for conversation_id in conversation_ids if conversation_id is not None}
    if not wanted:
        return {}
    chat = models.Conversation
    rows = db.execute(select(chat.id, chat.title).where(chat.id.in_(wanted), chat.user_id == user_id))
    return {row_id: title for row_id, title in rows}


__all__ = ["chat_titles", "chats_of_runs"]
