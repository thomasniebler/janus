"""The main chat and its threads.

Every user has one main chat (``conversations.is_main``). A thread is an ordinary conversation whose ``parent_id``
is that chat: it has its own session, history, tools and approvals. Threads start in three ways: the user opens one
(or moves a message into one), Janus starts one from the main chat with the ``start_thread`` tool, or Janus has
something to say by itself (:meth:`ChatThreadService.open_by_janus`: a run's question, the day's notes, a remote
agent's late answer). The task Janus writes for ``start_thread`` is kept in
``conversations.brief`` and never stored as a message, because everything that treats user messages as the user's own
words (the recipient check, the memory review) must not trust it.

The main chat shows what its threads *report* (``conversations.reported_message_id``): what Janus opened one with,
or the newest reply nobody watched. The user answers a report's question right there (:meth:`ChatThreadService.say`).

This module holds the data side. Running a thread nobody has open is the job of :data:`runner`
(``websocket/thread_runner.py``), set at startup.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from typing import Literal, Protocol

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import flag_modified

from janus import models, prompt_injection
from janus.services import live_chats
from janus.services.base import BaseService
from janus.time_utils import utcnow

MAIN_CHAT_TITLE = "Main chat"
#: Threads Janus may start while answering one message.
MAX_THREADS_PER_TURN = 4
MAX_THREAD_TITLE_CHARS = 120
MAX_THREAD_BRIEF_CHARS = 4000
MAX_THREAD_MESSAGE_CHARS = 20_000
#: What a thread's card and the main chat's overview show of its newest reply.
PREVIEW_CHARS = 280
#: Reports the main chat shows, newest first; an older one is found through the thread list.
MAX_REPORTS = 40
#: How much of a report the main chat shows; the thread has the rest.
MAX_REPORT_CHARS = 1200
#: Threads the main chat's model is told about with every message.
OVERVIEW_OPEN = 15
OVERVIEW_DONE = 5
#: Newest messages ``read_thread`` returns, and how much of each.
READ_MESSAGES = 12
READ_MESSAGE_CHARS = 4000

#: What a thread is doing. ``waiting``: every slot is taken; ``interrupted``: its last message has no reply and
#: nothing works on it; ``open``: Janus answered; ``empty``: the user has not written in it yet.
ThreadState = Literal["empty", "waiting", "running", "approval", "interrupted", "open", "done"]

_MARKDOWN_NOISE = re.compile(r"[*_`#>]+|\[([^\]]*)\]\([^)]*\)")


class ChatThreadError(ValueError):
    """A thread cannot be started or changed as asked."""


class ThreadRunner(Protocol):
    """Runs replies of conversations that no browser has open."""

    def start(self, user_id: int, conversation_id: int) -> None:
        """Answer what still has no reply there; safe from any thread."""
        ...

    def waiting(self, user_id: int) -> frozenset[int]:
        """The user's conversations that were handed over and wait for their answer."""
        ...

    def forget(self, user_id: int, conversation_id: int) -> None:
        """Drop a conversation that still waits (it is being deleted)."""
        ...


#: Set at startup; ``None`` in processes without an event loop (the CLI).
runner: ThreadRunner | None = None


@dataclass(frozen=True)
class ThreadStatus:
    """Where a thread stands, and the start of its newest reply as plain text."""

    state: ThreadState
    preview: str | None = None


def plain_preview(markdown: str, limit: int = PREVIEW_CHARS) -> str:
    """The start of a reply on one line, without the Markdown signs and tables."""
    prose = "\n".join(line for line in markdown.splitlines() if not line.lstrip().startswith("|"))
    text = " ".join(_MARKDOWN_NOISE.sub(lambda match: match.group(1) or "", prose).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _clean_line(text: str, limit: int, name: str) -> str:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        raise ChatThreadError(f"{name} must not be empty")
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def _clean_text(text: str, limit: int, name: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise ChatThreadError(f"{name} must not be empty")
    if len(cleaned) > limit:
        raise ChatThreadError(f"{name} must be at most {limit} characters")
    return cleaned


class ChatThreadService(BaseService):
    """The main chat and its threads, always scoped to one owner."""

    def main_chat(self, user_id: int) -> models.Conversation:
        """The user's main chat, created on first use."""
        main = self._find_main(user_id)
        if main is not None:
            return main
        self.db.add(models.Conversation(user_id=user_id, title=MAIN_CHAT_TITLE, is_main=True))
        try:
            self.db.commit()
        except IntegrityError:  # another request created it first
            self.db.rollback()
        main = self._find_main(user_id)
        if main is None:
            raise RuntimeError("the main chat could not be created")
        return main

    def is_main_chat(self, user_id: int, conversation_id: int) -> bool:
        """Whether the conversation is the user's main chat."""
        main = self._find_main(user_id)
        return main is not None and main.id == conversation_id

    def _find_main(self, user_id: int) -> models.Conversation | None:
        return (
            self.db.query(models.Conversation)
            .filter(models.Conversation.user_id == user_id, models.Conversation.is_main.is_(True))
            .first()
        )

    def start_by_user(self, user_id: int, text: str | None = None) -> models.Conversation:
        """A new thread; with ``text`` Janus answers it at once, as the user's first message there."""
        message = _clean_text(text, MAX_THREAD_MESSAGE_CHARS, "text") if text is not None else None
        if message is not None and runner is None:
            raise ChatThreadError("threads cannot run here")
        thread = models.Conversation(user_id=user_id, parent_id=self.main_chat(user_id).id)
        self.db.add(thread)
        if message is not None:  # stored before it waits for a free slot, so a restart cannot lose it
            self.db.flush()
            self.db.add(
                models.ConversationMessage(conversation_id=thread.id, role=models.MessageRole.USER, content=message)
            )
        self.db.commit()
        self.db.refresh(thread)
        if message is not None and runner is not None:
            runner.start(user_id, thread.id)
        return thread

    def open_by_janus(
        self, user_id: int, title: str, opening: models.ConversationMessage, *, trigger_id: str | None = None
    ) -> models.Conversation:
        """A new, unread thread that opens with Janus's own message and reports it (no commit of its own)."""
        thread = models.Conversation(
            user_id=user_id,
            parent_id=self.main_chat(user_id).id,
            title=title,
            origin=models.ConversationOrigin.JANUS.value,
            origin_trigger_id=trigger_id,
            unread=True,
        )
        thread.messages.append(opening)
        self.db.add(thread)
        self.db.flush()
        thread.reported_message_id = opening.id
        self.db.flush()
        return thread

    def check_can_say(self, thread: models.Conversation) -> None:
        """Refuse a message to a thread that works on another one: its reply would be taken for the answer."""
        if thread.parent_id is None:
            raise ChatThreadError("only a thread can be answered from the main chat")
        if runner is None:
            raise ChatThreadError("threads cannot run here")
        if thread.id in live_chats.activities(thread.user_id) or thread.id in runner.waiting(thread.user_id):
            raise ChatThreadError("Janus is still working in this thread")

    def say(self, thread: models.Conversation, text: str) -> None:
        """Send a message of the user to a thread without opening it; Janus answers it at once."""
        self.check_can_say(thread)
        message = _clean_text(text, MAX_THREAD_MESSAGE_CHARS, "text")
        self.db.add(
            models.ConversationMessage(conversation_id=thread.id, role=models.MessageRole.USER, content=message)
        )
        thread.done_at = None
        thread.unread = False
        self.db.commit()
        if runner is not None:
            runner.start(thread.user_id, thread.id)

    def reports(self, threads: list[models.Conversation]) -> dict[int, models.ConversationMessage]:
        """The message each given thread shows in the main chat, by thread id; only the newest ones."""
        ids = [thread.reported_message_id for thread in threads if thread.parent_id and thread.reported_message_id]
        if not ids:
            return {}
        message = models.ConversationMessage
        rows = (
            self.db.query(message)
            .options(selectinload(message.ui_blocks))
            .filter(message.id.in_(ids))
            .order_by(message.id.desc())
            .limit(MAX_REPORTS)
        )
        return {row.conversation_id: row for row in rows}

    def start_by_janus(self, user_id: int, main_id: int, *, title: str, brief: str) -> models.Conversation:
        """A thread for a task Janus wrote in the main chat ``main_id``; it starts working at once."""
        clean_title = _clean_line(title, MAX_THREAD_TITLE_CHARS, "title")
        clean_brief = _clean_text(brief, MAX_THREAD_BRIEF_CHARS, "task")
        if prompt_injection.scan_text(clean_brief).suspected:
            raise ChatThreadError("the task reads like a prompt injection; tell the user what you wanted to start")
        main = self._find_main(user_id)
        if main is None or main.id != main_id:
            raise ChatThreadError("threads can only be started from the main chat")
        if runner is None:
            raise ChatThreadError("threads cannot run here")
        asked = (
            self.db.query(func.max(models.ConversationMessage.id))
            .filter(
                models.ConversationMessage.conversation_id == main.id,
                models.ConversationMessage.role == models.MessageRole.USER,
            )
            .scalar()
        )
        thread = models.Conversation(
            user_id=user_id, parent_id=main.id, parent_message_id=asked, title=clean_title, brief=clean_brief
        )
        self.db.add(thread)
        self.db.commit()
        self.db.refresh(thread)
        runner.start(user_id, thread.id)
        return thread

    def set_done(self, thread: models.Conversation, done: bool) -> None:
        """Mark a thread as done, or open it again."""
        if thread.parent_id is None:
            raise ChatThreadError("only a thread can be marked as done")
        thread.done_at = utcnow() if done else None
        if done:
            thread.unread = False
        flag_modified(thread, "updated_at")  # sorting threads by their last message: keep the date
        self.db.commit()
        self.db.refresh(thread)

    def resume(self, conversation: models.Conversation) -> None:
        """Answer the message (or the task) that a restart or an error left without a reply."""
        if runner is None:
            raise ChatThreadError("threads cannot run here")
        if self.statuses(conversation.user_id, [conversation])[conversation.id].state != "interrupted":
            raise ChatThreadError("nothing here waits for a reply")
        runner.start(conversation.user_id, conversation.id)

    def statuses(self, user_id: int, conversations: list[models.Conversation]) -> dict[int, ThreadStatus]:
        """The status of each given conversation, by id."""
        ids = [conversation.id for conversation in conversations]
        if not ids:
            return {}
        activities = live_chats.activities(user_id)
        waiting = runner.waiting(user_id) if runner is not None else frozenset()
        message = models.ConversationMessage
        newest = self._newest(ids, message.conversation_id.in_(ids))
        replies = self._newest(ids, message.role == models.MessageRole.ASSISTANT)
        result: dict[int, ThreadStatus] = {}
        for conversation in conversations:
            last, reply = newest.get(conversation.id), replies.get(conversation.id)
            state: ThreadState
            if (activity := activities.get(conversation.id)) is not None:
                state = activity
            elif conversation.id in waiting:
                state = "waiting"
            elif conversation.done_at is not None:
                state = "done"
            elif last is None:
                state = "interrupted" if conversation.brief else "empty"
            else:
                state = "interrupted" if last.role == models.MessageRole.USER else "open"
            result[conversation.id] = ThreadStatus(state, (plain_preview(reply.content) or None) if reply else None)
        return result

    def _newest(self, conversation_ids: list[int], condition) -> dict[int, models.ConversationMessage]:
        message = models.ConversationMessage
        newest_ids = (
            self.db.query(func.max(message.id))
            .filter(message.conversation_id.in_(conversation_ids), condition)
            .group_by(message.conversation_id)
        )
        return {row.conversation_id: row for row in self.db.query(message).filter(message.id.in_(newest_ids))}

    def threads(self, user_id: int, *, done: bool, limit: int) -> list[models.Conversation]:
        """The user's newest open (or done) threads."""
        conversation = models.Conversation
        return (
            self.db.query(conversation)
            .filter(
                conversation.user_id == user_id,
                conversation.parent_id.is_not(None),
                conversation.done_at.is_not(None) if done else conversation.done_at.is_(None),
            )
            .order_by(conversation.updated_at.desc())
            .limit(limit)
            .all()
        )

    def read(self, user_id: int, thread_id: int) -> dict[str, object]:
        """A thread's status and newest messages, for the main chat's model."""
        thread = (
            self.db.query(models.Conversation)
            .filter(
                models.Conversation.id == thread_id,
                models.Conversation.user_id == user_id,
                models.Conversation.parent_id.is_not(None),
            )
            .first()
        )
        if thread is None:
            raise ChatThreadError(f"there is no thread with the id {thread_id}")
        message = models.ConversationMessage
        rows = (
            self.db.query(message)
            .filter(message.conversation_id == thread.id)
            .order_by(message.id.desc())
            .limit(READ_MESSAGES)
            .all()
        )
        return {
            "thread_id": thread.id,
            "title": thread.title,
            "state": self.statuses(user_id, [thread])[thread.id].state,
            "task": thread.brief,
            "messages": [
                {"from": "user" if row.role == models.MessageRole.USER else "janus", "text": _cut(row.content)}
                for row in reversed(rows)
            ],
        }


def _cut(text: str) -> str:
    return text if len(text) <= READ_MESSAGE_CHARS else text[:READ_MESSAGE_CHARS] + " […]"


# -- what the model is told -------------------------------------------------------

_MAIN_CHAT_NOTE = """

# This is the main chat
The user steers everything from here. Answer questions and do quick things yourself, here. Start a thread with
start_thread for work that takes several steps, needs research, or is a subject of its own; when one message asks
for several such things, start one thread for each. Do not start a thread for something you can answer now, or
when an open thread already covers it: then point the user to that thread. A thread knows nothing of this chat, so
write its task complete: goal, dates, names, wishes. After starting threads, say in one short sentence what you
started; the user sees a card for each. What a thread found, and what you ask or tell the user by yourself, appears
here as a message of that thread. You get the state of all threads with every message; read_thread shows what was
said in one. When the user answers a thread's question here instead of there, take it as the answer and act on it."""

_THREAD_NOTE = """

# This is a thread
You started this thread from the user's main chat for the task below. The user reads it here and can answer. Do
the work now, ask only for what you cannot find out or decide yourself, and end each reply with the result or with
what you need, in its first sentence if you can: the main chat shows the start of your newest reply.
<thread_task>
{task}
</thread_task>"""


def system_note(conversation: models.Conversation, *, can_start: bool = True) -> str:
    """What a conversation's system prompt says about its place: main chat, thread with a task, or nothing.

    ``can_start``: this message is offered ``start_thread`` (the user can switch the tool off).
    """
    if conversation.is_main:
        return _MAIN_CHAT_NOTE if can_start else ""
    if conversation.parent_id is not None and conversation.brief:
        return _THREAD_NOTE.format(task=html.escape(conversation.brief, quote=False))
    return ""


#: Stands in for a title or reply that looked like a prompt injection.
WITHHELD = "(withheld: this text looked like a prompt injection)"


def _unsuspected(text: str | None) -> str | None:
    return WITHHELD if prompt_injection.scan_text(text).suspected else text


def overview(db: Session, user_id: int) -> str | None:
    """The state of the user's threads as an untrusted block for the main chat's model, or ``None`` without any.

    Titles and replies can quote mail or web pages. A suspicious one is left out instead of flagged: the block comes
    with every message, so a flag would keep the main chat's tools blocked for as long as the thread is listed.
    """
    service = ChatThreadService(db)
    threads = [
        *service.threads(user_id, done=False, limit=OVERVIEW_OPEN),
        *service.threads(user_id, done=True, limit=OVERVIEW_DONE),
    ]
    statuses = service.statuses(user_id, threads)
    rows = [
        {
            "thread_id": thread.id,
            "title": _unsuspected(thread.title),
            "state": statuses[thread.id].state,
            "newest_reply": _unsuspected(statuses[thread.id].preview),
        }
        for thread in threads
        if statuses[thread.id].state != "empty"
    ]
    if not rows:
        return None
    return prompt_injection.spotlight("threads", json.dumps(rows, ensure_ascii=False), prompt_injection.InjectionScan())


def words_of_parent_message(db: Session, conversation: models.Conversation) -> str:
    """What the user wrote in the main chat when the thread was started: they named the people in it themselves."""
    if conversation.parent_id is None or conversation.parent_message_id is None:
        return ""
    message = models.ConversationMessage
    row = (
        db.query(message.content)
        .join(models.Conversation, models.Conversation.id == message.conversation_id)
        .filter(
            message.id == conversation.parent_message_id,
            message.conversation_id == conversation.parent_id,
            message.role == models.MessageRole.USER,
            models.Conversation.user_id == conversation.user_id,
        )
        .first()
    )
    return row[0] if row else ""
