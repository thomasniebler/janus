"""Runs replies in conversations no browser has open: threads started from the main chat.

:class:`ThreadClient` is a chat client that hands one frame to
:func:`~janus.websocket.chat.serve_chat`, then leaves; the session works on by itself and a browser that opens the
conversation joins it (``websocket/chat_inbox.py``). At most :data:`MAX_RUNNING` per user work at once, the others
wait in order.

What waits or runs is also a ``thread_replies`` row, so it outlives the process: :meth:`ThreadRunner.resume_owed`
picks the rows up after a start. A reply that was cut off is begun once more; cut off twice, it is left to the user
(the thread shows as interrupted), because a reply that takes the process down would do so at every start. A reply
that fails is not retried at all: its error is shown.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import threading
from collections import deque
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import WebSocketDisconnect, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from janus import database, models
from janus.services import chat_threads, live_chats
from janus.websocket.chat import serve_chat
from janus.websocket.chat_inbox import ChatClient, ChatInbox

logger = logging.getLogger("janus")

#: Replies per user that run at once without a browser.
MAX_RUNNING = 4
#: How often a reply is begun before a cut-off one is left to the user.
MAX_ATTEMPTS = 2


def _owe(user_id: int, conversation_id: int, again: bool = False) -> None:
    """Note that the conversation is owed a reply; ``again``: a new one, so its attempts start over."""
    with database.SessionLocal() as db:
        row = db.get(models.ThreadReply, conversation_id)
        if row is None:
            owned = select(models.Conversation.id).where(
                models.Conversation.id == conversation_id, models.Conversation.user_id == user_id
            )
            if db.execute(owned).first() is None:
                return  # deleted meanwhile, or not this user's
            db.add(models.ThreadReply(conversation_id=conversation_id, user_id=user_id))
        elif again:
            row.attempts = 0
        db.commit()


def _begin(conversation_id: int) -> None:
    """Count one more begun reply."""
    with database.SessionLocal() as db:
        db.execute(
            update(models.ThreadReply)
            .where(models.ThreadReply.conversation_id == conversation_id)
            .values(attempts=models.ThreadReply.attempts + 1)
        )
        db.commit()


def _settle(conversation_id: int) -> None:
    """The reply is there, failed for good, or its conversation is gone: nothing is owed."""
    with database.SessionLocal() as db:
        db.execute(delete(models.ThreadReply).where(models.ThreadReply.conversation_id == conversation_id))
        db.commit()


def _owed() -> list[tuple[int, int]]:
    """Whom replies are owed after a start, oldest first; what was cut off too often is dropped."""
    with database.SessionLocal() as db:
        db.execute(delete(models.ThreadReply).where(models.ThreadReply.attempts >= MAX_ATTEMPTS))
        db.commit()
        rows = db.query(models.ThreadReply).order_by(models.ThreadReply.queued_at, models.ThreadReply.conversation_id)
        return [(row.user_id, row.conversation_id) for row in rows]


def _log_failure(future: asyncio.Future[None]) -> None:
    if not future.cancelled() and future.exception() is not None:
        logger.warning("Could not note an owed thread reply: %s", future.exception())


class ThreadClient:
    """A chat client that says one thing and leaves."""

    def __init__(self, frame: str) -> None:
        """Hand ``frame`` to the session."""
        self.is_open = True
        self._frame: str | None = frame
        #: Set once the session has queued the frame.
        self.delivered = asyncio.Event()

    async def close(self, code: int = status.WS_1000_NORMAL_CLOSURE) -> None:
        """The session ended."""
        self.is_open = False

    async def receive_text(self) -> str:
        """The frame, then the end of the connection."""
        if self._frame is not None:
            frame, self._frame = self._frame, None
            return frame
        self.delivered.set()
        raise WebSocketDisconnect(status.WS_1000_NORMAL_CLOSURE)

    async def send_text(self, frame: str) -> None:
        """Nobody reads along; the reply is stored."""


class ThreadRunner:
    """The queue and the running replies of every user; implements :class:`chat_threads.ThreadRunner`."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Run everything on ``loop``, the app's event loop."""
        self._loop = loop
        self._lock = threading.Lock()
        self._waiting: dict[int, deque[int]] = {}
        #: Conversations that hold a slot, whether their reply has begun yet or not.
        self._running: dict[int, set[int]] = {}
        #: Conversations that get another look once their slot is free.
        self._again: set[tuple[int, int]] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        #: One thread, so that what is owed is written in the order it happened.
        self._notes = ThreadPoolExecutor(max_workers=1, thread_name_prefix="janus-thread-replies")

    def start(self, user_id: int, conversation_id: int, *, again: bool = False) -> None:
        """Answer what still has no reply in the conversation; ``again``: also what comes up during its reply."""
        self._enqueue(user_id, conversation_id, again=again, owe=True)

    def _owe_if_wanted(self, user_id: int, conversation_id: int) -> None:
        """Note the owed reply, unless the conversation was forgotten before this write had its turn."""
        if conversation_id in self.waiting(user_id):
            _owe(user_id, conversation_id)

    def resume_owed(self) -> int:
        """Take up the replies an earlier process still owed; returns how many."""
        owed = _owed()
        for user_id, conversation_id in owed:
            self._enqueue(user_id, conversation_id)  # the row is there already
        if owed:
            logger.info("Taking up %d thread replies that a restart cut off", len(owed))
        return len(owed)

    def _note(self, work: Callable[..., None], *args: object) -> asyncio.Future[None]:
        """Run a small database write off the event loop; one at a time, in the order they were asked for."""
        future = self._loop.run_in_executor(self._notes, work, *args)
        future.add_done_callback(_log_failure)
        return future

    def _enqueue(self, user_id: int, conversation_id: int, *, again: bool = False, owe: bool = False) -> None:
        """Line the conversation up, unless it already waits or runs; ``owe``: and note the reply as owed."""
        with self._lock:
            queue = self._waiting.setdefault(user_id, deque())
            if conversation_id in queue:
                return
            if conversation_id in self._running.get(user_id, set()):
                if again:
                    self._again.add((user_id, conversation_id))
                return
            queue.append(conversation_id)
        if owe:
            # Asked for before the slot is filled, so the row is there when the reply is counted as begun. On a
            # worker thread, after the caller: its transaction may still hold the database's write lock.
            self._loop.call_soon_threadsafe(self._note, self._owe_if_wanted, user_id, conversation_id)
        live_chats.announce(user_id)
        # In an empty context: with the tool call's own, the agent stream of the main chat would take the thread's
        # replies and tool calls for its own and show them in the main chat's reply.
        self._loop.call_soon_threadsafe(self._fill, user_id, context=contextvars.Context())

    def waiting(self, user_id: int) -> frozenset[int]:
        """The user's conversations that wait for a slot or hold one."""
        with self._lock:
            return frozenset({*self._waiting.get(user_id, ()), *self._running.get(user_id, ())})

    def forget(self, db: Session, user_id: int, conversation_id: int) -> None:
        """Drop what waits for a conversation that is closed or deleted.

        The owed reply goes in the caller's own transaction (which the caller commits): a write of its own here
        would have to wait for that transaction, or land in the middle of it.
        """
        with self._lock:
            self._again.discard((user_id, conversation_id))
            queue = self._waiting.get(user_id)
            if queue is not None:
                self._waiting[user_id] = deque(item for item in queue if item != conversation_id)
        db.execute(delete(models.ThreadReply).where(models.ThreadReply.conversation_id == conversation_id))

    def _fill(self, user_id: int) -> None:
        """Give free slots to what waits, in order."""
        while True:
            with self._lock:
                queue = self._waiting.get(user_id)
                running = self._running.setdefault(user_id, set())
                if not queue or len(running) >= MAX_RUNNING:
                    if not queue:
                        self._waiting.pop(user_id, None)
                    if not running:
                        del self._running[user_id]
                    return
                conversation_id = queue.popleft()
                running.add(conversation_id)
            self._keep(self._run(user_id, conversation_id))

    def _keep(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = self._loop.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _run(self, user_id: int, conversation_id: int) -> None:
        """Hold one slot until the conversation has nothing left to answer."""
        socket = ThreadClient(json.dumps({"type": "continue"}))
        delivered = self._loop.create_task(socket.delivered.wait())
        #: Whether the reply came to its own end; a cancelled one (the process stops) stays owed.
        ended = False
        try:
            await self._note(_begin, conversation_id)
            serving = self._keep(self._serve(socket, user_id, conversation_id))
            await asyncio.wait({serving, delivered}, return_when=asyncio.FIRST_COMPLETED)
            session = live_chats.get(user_id, conversation_id)
            if socket.delivered.is_set() and isinstance(session, ChatInbox):
                await session.idle.wait()  # a browser may keep the session itself open much longer
            ended = True
        finally:
            delivered.cancel()
            with self._lock:
                self._running[user_id].discard(conversation_id)
                again = (user_id, conversation_id) in self._again
                if again:
                    self._again.discard((user_id, conversation_id))
                    self._waiting.setdefault(user_id, deque()).append(conversation_id)
            if ended:
                if again:
                    self._note(_owe, user_id, conversation_id, True)
                else:
                    self._note(_settle, conversation_id)
            live_chats.announce(user_id)
            self._fill(user_id)

    async def _serve(self, socket: ThreadClient, user_id: int, conversation_id: int) -> None:
        with database.SessionLocal() as db:
            user = db.get(models.User, user_id)
            if user is None:
                return
            db.expunge(user)
        try:
            # `page_ui`: UI blocks are stored with the reply; page actions answer "disconnected" without a page.
            await serve_chat(ChatClient(socket, tool_events=True, page_ui=True, resume=False), user, conversation_id)
        except Exception:  # nobody awaits this; the session reports its own failures
            logger.exception("Thread %s of user %s failed", conversation_id, user_id)


def bind_to_running_loop() -> ThreadRunner:
    """Run threads on the app's event loop (startup); the caller resumes what is owed once the database is ready."""
    chat_threads.runner = runner = ThreadRunner(asyncio.get_running_loop())
    return runner
