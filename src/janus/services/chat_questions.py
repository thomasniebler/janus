"""Questions with buttons: the ``replies`` UI block, and what the user made of it.

A ``replies`` block offers the answers the user is likely to give; the clients add *Skip* to every one. An
answer is sent as an ordinary chat message (:func:`answer_text`). Skip sends nothing, so it costs no model
call: the block's row keeps it (``answered_at`` set, ``answer`` empty), the chat's next turn hears of it
(:func:`with_skipped`), and so does the Secretary (``secretary_service``).

Janus asks in two ways: with ``render_ui`` in a chat reply, or with the ``options`` of ``start_conversation``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services import ui_blocks
from janus.services.chat_threads import ChatThreadService
from janus.time_utils import utcnow

REPLIES = "replies"
#: Skipped questions a chat turn is told about, newest first.
MAX_SKIPPED_IN_NOTE = 10


class QuestionError(ValueError):
    """The question or the chosen answer does not exist."""


def clean_options(options: Iterable[str] | None) -> list[str]:
    """Return a question's answers without blanks and repeats; refuses too many or overlong ones."""
    cleaned = list(dict.fromkeys(text for option in options or () if (text := " ".join(str(option).split()))))
    ui_blocks.validate_block({"type": REPLIES, "options": cleaned})
    return cleaned


def add_question(message: models.ConversationMessage, title: str, options: Sequence[str]) -> None:
    """Put the buttons for one question under a stored message."""
    block = ui_blocks.validate_block({"type": REPLIES, "title": title, "options": list(options)})
    message.ui_blocks.append(ui_blocks.to_row(block, len(message.ui_blocks)))


def answer_text(payload: dict[str, Any], option: int) -> str:
    """The chat message an answer sends: it names the question, so several can stand under one message."""
    options = payload.get("options") or []
    if not 0 <= option < len(options):
        raise QuestionError("no such answer")
    title = payload.get("title")
    if not title:
        return str(options[option])
    return f"{title}{'' if title[-1] in '?!.:' else ':'} {options[option]}"


def _questions(db: Session, conversation_id: int):
    return (
        db.query(models.ConversationUIBlock)
        .join(models.ConversationMessage)
        .filter(
            models.ConversationMessage.conversation_id == conversation_id,
            models.ConversationUIBlock.block_type == REPLIES,
        )
    )


def owned_question(db: Session, user_id: int, row_id: int) -> models.ConversationUIBlock | None:
    """The user's own question by its row id, or ``None``."""
    return (
        db.query(models.ConversationUIBlock)
        .join(models.ConversationMessage)
        .join(models.Conversation)
        .filter(
            models.ConversationUIBlock.id == row_id,
            models.ConversationUIBlock.block_type == REPLIES,
            models.Conversation.user_id == user_id,
        )
        .first()
    )


def _close_skipped(db: Session, conversation: models.Conversation) -> None:
    """A thread Janus opened is done once all it asked was skipped and the user wrote nothing in it (no commit)."""
    if conversation.parent_id is None or conversation.origin != models.ConversationOrigin.JANUS.value:
        return
    db.flush()
    rows = _questions(db, int(conversation.id)).all()
    wrote = any(message.role == models.MessageRole.USER for message in conversation.messages)
    if not wrote and all(row.answered_at is not None and row.answer is None for row in rows):
        conversation.done_at = utcnow()
        conversation.unread = False


def answer_from_outside(db: Session, conversation: models.Conversation, block_id: str, option: int) -> None:
    """Answer a thread's question without opening the thread: Janus goes on there at once."""
    row = _questions(db, int(conversation.id)).filter(models.ConversationUIBlock.block_id == block_id).first()
    if row is None:
        raise QuestionError("no such question")
    if row.answered_at is not None:
        return  # pressed twice, or on another device
    threads = ChatThreadService(db)
    threads.check_can_say(conversation)
    text = answer_text(row.payload, option)
    settle(db, conversation, block_id, option)
    threads.say(conversation, text)


def settle(
    db: Session, conversation: models.Conversation, block_id: str, option: int | None
) -> models.ConversationUIBlock:
    """Keep the user's answer to one question (``None`` skips it); the first answer stays."""
    row = _questions(db, int(conversation.id)).filter(models.ConversationUIBlock.block_id == block_id).first()
    if row is None:
        raise QuestionError("no such question")
    if option is not None:
        answer_text(row.payload, option)  # refuses an unknown one
    if row.answered_at is None:
        row.answered_at = utcnow()
        row.answer = None if option is None else row.payload["options"][option]
        if option is None:
            _close_skipped(db, conversation)
        conversation.updated_at = utcnow()  # a change of the conversation, so every open page shows the answer
        db.commit()
    return row


def skip_unread(db: Session, conversation: models.Conversation) -> None:
    """Skip a conversation from outside: its open question, when it has just one.

    A digest asks several, and its title names none of them, so they stay open: skipping one closes it for good.
    """
    rows = _questions(db, int(conversation.id)).filter(models.ConversationUIBlock.answered_at.is_(None)).all()
    if len(rows) == 1:
        rows[0].answered_at = utcnow()
        _close_skipped(db, conversation)
        db.commit()


def with_skipped(db: Session, conversation_id: int, message: str) -> str:
    """The model's copy of a chat ``message``, after a note about the questions the user skipped (never stored)."""
    rows = (
        _questions(db, conversation_id)
        .filter(models.ConversationUIBlock.answered_at.is_not(None), models.ConversationUIBlock.answer.is_(None))
        .order_by(models.ConversationUIBlock.id.desc())
        .limit(MAX_SKIPPED_IN_NOTE)
    )
    titles = [f"- {row.payload.get('title') or 'an untitled question'}" for row in rows]
    if not titles:
        return message
    return "(The user pressed Skip on these questions of yours. Do not ask them again.)\n" + (
        prompt_injection.prepared_context_block("skipped questions", "\n".join(titles)) + f"\n\n{message}"
    )


__all__ = [
    "REPLIES",
    "QuestionError",
    "add_question",
    "answer_from_outside",
    "answer_text",
    "clean_options",
    "owned_question",
    "settle",
    "skip_unread",
    "with_skipped",
]
