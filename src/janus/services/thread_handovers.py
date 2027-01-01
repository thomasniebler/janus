"""Passing parts of a main chat message on to the threads they belong to.

Janus picks the thread (the ``send_to_thread`` tool), but not the words: only whole sentences the user just wrote in
the main chat are passed on, because a thread takes its user messages for the user's own words (the recipient check
trusts them). The files attached to that message go along, wherever its words go. An
approval is never given this way; it needs the thread's approval card.

The user sees under their message where each part went and can move it. What a thread did with it until then stays.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import takewhile

from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services import chat_approvals, chat_threads, live_chats
from janus.services.chat_threads import ChatThreadError, ChatThreadService
from janus.time_utils import utcnow

#: Handovers the main chat shows; older ones scrolled far away.
MAX_LISTED = 200
#: Threads Janus may pass parts of one message to.
MAX_PER_TURN = 8
MAX_MOVED_IN_NOTE = 5
#: Typographic marks as the plain ones the patterns below know (one character each, so positions stay).
_PLAIN_MARKS = str.maketrans("…”“»’•", '."""\'-')
_STARTS_SENTENCE = re.compile(r"(?:^|[.!?][\"')\]]*\s|\n)\s*(?:[-*]\s+|\d+[.)]\s+)?$")
_ENDS_SENTENCE = re.compile(r"[.!?][\"')\]]*$")


def _just_said(db: Session, main_id: int) -> list[models.ConversationMessage]:
    """What the user wrote in the main chat since Janus's last reply there."""
    message = models.ConversationMessage
    rows = db.query(message).filter(message.conversation_id == main_id).order_by(message.id.desc()).yield_per(20)
    return list(takewhile(lambda row: row.role == models.MessageRole.USER, rows))


def _is_whole(text: str, words: str) -> bool:
    """Whether ``words`` stand in ``text`` as whole sentences, so cutting cannot turn a "don't" into a "do"."""
    text, words = text.translate(_PLAIN_MARKS), words.translate(_PLAIN_MARKS)
    for start in range(len(text) - len(words) + 1):
        if not text.startswith(words, start):
            continue
        before, after = text[:start], text[start + len(words) :]
        starts = _STARTS_SENTENCE.search(before) is not None
        ends = not after.strip() or after.lstrip(" \t\r").startswith("\n") or _ENDS_SENTENCE.search(words) is not None
        if starts and ends:
            return True
    return False


def _own_words(db: Session, main_id: int, words: str) -> tuple[str, list[models.ChatAttachment]]:
    """The words, checked, and what the user attached to the message they stand in."""
    cleaned = (words or "").strip()
    if not cleaned:
        raise ChatThreadError("words must not be empty")
    source = next((row for row in _just_said(db, main_id) if _is_whole(row.content, cleaned)), None)
    if source is None:
        raise ChatThreadError(
            "words must be whole sentences copied exactly from the user's newest message; pass the full message if "
            "one sentence covers several subjects"
        )
    return cleaned, list(source.attachments)


def owned_thread(db: Session, user_id: int, thread_id: int) -> models.Conversation:
    """The user's own thread, or :class:`ChatThreadError`."""
    conversation = models.Conversation
    thread = (
        db.query(conversation)
        .filter(conversation.id == thread_id, conversation.user_id == user_id, conversation.parent_id.is_not(None))
        .first()
    )
    if thread is None:
        raise ChatThreadError(f"there is no thread with the id {thread_id}")
    return thread


def _deliver(db: Session, thread: models.Conversation, text: str, attachments: Sequence[models.ChatAttachment]) -> bool:
    """Send the user's words to a thread; whether they joined a reply that already runs (files wait for its end)."""
    session = live_chats.get(thread.user_id, thread.id)
    joins = session is not None and session.activity is not None and not attachments
    if session is not None and session.post(text, [str(row.id) for row in attachments]):
        return joins
    ChatThreadService(db).add_message(thread, text, attachments)
    return False


def _attached_to(db: Session, thread: models.Conversation, text: str) -> list[models.ChatAttachment]:
    """The files that came with these words: into the thread, or, while they wait there, into the main chat."""
    message = models.ConversationMessage
    row = (
        db.query(message)
        .filter(message.conversation_id == thread.id, message.role == models.MessageRole.USER, message.content == text)
        .order_by(message.id.desc())
        .first()
    )
    if row is None:
        said = db.query(message).filter(
            message.conversation_id == thread.parent_id,
            message.role == models.MessageRole.USER,
            message.attachments.any(),
        )
        newest = said.order_by(message.id.desc()).limit(MAX_LISTED)
        row = next((source for source in newest if _is_whole(source.content, text)), None)
    return list(row.attachments) if row is not None else []


def hand_over(db: Session, user_id: int, main_id: int, thread_id: int, words: str) -> models.ChatHandover:
    """Pass whole sentences of the user's newest main chat message on to one of their threads."""
    if chat_threads.runner is None:
        raise ChatThreadError("threads cannot run here")
    thread = owned_thread(db, user_id, thread_id)
    text, attachments = _own_words(db, main_id, words)
    row = models.ChatHandover(user_id=user_id, thread_id=thread.id, text=text, reopened=thread.done_at is not None)
    db.add(row)
    db.commit()
    row.joined = _deliver(db, thread, text, attachments)
    db.commit()
    return row


def listed(db: Session, user_id: int) -> list[models.ChatHandover]:
    """Where the user's words went, newest first; what they moved back to the main chat is left out."""
    row = models.ChatHandover
    return (
        db.query(row)
        .filter(row.user_id == user_id, row.moved_at.is_(None))
        .order_by(row.id.desc())
        .limit(MAX_LISTED)
        .all()
    )


def owned(db: Session, user_id: int, handover_id: int) -> models.ChatHandover | None:
    """The user's own handover, unless it was moved back to the main chat."""
    row = models.ChatHandover
    return db.query(row).filter(row.id == handover_id, row.user_id == user_id, row.moved_at.is_(None)).first()


def _take_back(db: Session, thread: models.Conversation, row: models.ChatHandover) -> None:
    """Take the words out of a thread as far as that is possible: before a reply they vanish, later it is stopped."""
    message = models.ConversationMessage
    newest = db.query(message).filter(message.conversation_id == thread.id).order_by(message.id.desc()).first()
    is_newest = newest is not None and newest.role == models.MessageRole.USER and newest.content == row.text
    if row.joined or not is_newest:
        return
    if thread.id in live_chats.activities(thread.user_id):
        live_chats.stop(thread.user_id, thread.id)
        return
    db.delete(newest)
    db.flush()
    before = db.query(message.role).filter(message.conversation_id == thread.id).order_by(message.id.desc()).first()
    still_asked = before.role == models.MessageRole.USER if before is not None else bool(thread.brief)
    if chat_threads.runner is not None and not still_asked:
        chat_threads.runner.forget(db, thread.user_id, thread.id)
    if row.reopened:
        thread.done_at = utcnow()
        chat_approvals.drop_waiting(db, thread.id)


def move(db: Session, row: models.ChatHandover, target: models.Conversation | None, *, new_thread: bool) -> None:
    """Move words to another thread, to a new one, or (neither) back to the main chat, where the app sends them."""
    source = owned_thread(db, row.user_id, row.thread_id)
    if target is not None and target.id == source.id:
        return
    if (target is not None or new_thread) and chat_threads.runner is None:
        raise ChatThreadError("threads cannot run here")
    attachments = _attached_to(db, source, row.text)
    _take_back(db, source, row)
    if target is None and not new_thread:
        row.moved_at = utcnow()
        db.commit()
        return
    db.add(
        models.ChatHandover(
            user_id=row.user_id, thread_id=source.id, text=row.text, moved_at=utcnow(), created_at=row.created_at
        )
    )
    db.commit()
    if target is None:
        target = ChatThreadService(db).start_by_user(row.user_id, row.text, attachments)
        reopened = joined = False
    else:
        reopened, joined = target.done_at is not None, _deliver(db, target, row.text, attachments)
    row.thread_id, row.reopened, row.joined = target.id, reopened, joined
    db.commit()


def with_moved(db: Session, conversation: models.Conversation, message: str) -> str:
    """The model's copy of a thread's ``message``, after a note about words the user moved elsewhere (never stored)."""
    if conversation.parent_id is None:
        return message
    row = models.ChatHandover
    rows = (
        db.query(row.text)
        .filter(row.thread_id == conversation.id, row.moved_at.is_not(None))
        .order_by(row.id.desc())
        .limit(MAX_MOVED_IN_NOTE)
    )
    moved = "\n".join(f"- {text}" for (text,) in rows)
    if not moved:
        return message
    note = prompt_injection.prepared_context_block("moved messages", moved)
    return f"(The user moved these messages out of this thread. Do not work on them here.)\n{note}\n\n{message}"
