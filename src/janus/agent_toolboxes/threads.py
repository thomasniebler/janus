"""Threads of the main chat: start one for a task, pass the user's words on to one, read one, finish one.

The main chat also looks up finished work here: ``search_history`` and ``open_history`` reach the lines of done
threads and finished subjects (``services/chat_episodes.py``), which is how Janus gets at what is no longer told to
it with every message.

The entry exists only in the user's main chat and its threads, so an unattended run gets none of the tools. A thread
gets only those about itself (``update_steps``, ``finish_thread``, ``link_todo``), so it cannot start or steer threads.

* ``start_thread`` creates a chat of the user's own and hands Janus's task to it; the thread works with the same tools
  and asks for the same approvals as any chat.
* ``send_to_thread`` passes on only whole sentences the user just wrote (``services/thread_handovers.py``), and never
  answers an approval.
* ``start_thread`` takes Janus's approach and steps, and ``update_steps`` ticks them off (``services/work_steps.py``).
* ``finish_thread`` takes effect when the reply is stored (``services/thread_todos.py``).
* ``read_thread``, ``search_history`` and ``open_history`` return outside text (a thread may quote mail or web
  pages), so their answers are scanned and marked like any untrusted read.

All but these three reads are in ``injection_guard.INJECTION_ESCALATED_TOOL_NAMES``: after a suspected prompt injection
they do nothing, because a thread would carry the injected task on with a clean trace.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session

from janus import event_logger, models
from janus.agent_task_runner import count_tool_rounds
from janus.agent_toolboxes.shared import ToolContext, TurnSource, run_isolated_tool_mutation
from janus.services import chat_episodes, chat_threads, live_chats, thread_handovers, thread_todos, work_steps
from janus.services.chat_threads import MAX_THREADS_PER_TURN, ChatThreadService
from janus.time_utils import utcnow
from janus.tool_registry import ToolBuildContext, ToolRegistryEntry

THREADS_TOOL_ID = chat_threads.TOOL_ID
START_THREAD_TOOL_NAME = "start_thread"
READ_THREAD_TOOL_NAME = "read_thread"
SEND_TO_THREAD_TOOL_NAME = "send_to_thread"
FINISH_THREAD_TOOL_NAME = "finish_thread"
LINK_TODO_TOOL_NAME = "link_todo"
UPDATE_STEPS_TOOL_NAME = "update_steps"
SEARCH_HISTORY_TOOL_NAME = "search_history"
OPEN_HISTORY_TOOL_NAME = "open_history"
_LOG_SOURCE = "ChatThreads"


#: Rounds of tool calls in the main chat after which work counts as bigger than one step.
QUICK_ROUNDS = 2

_BIGGER_NOTE = (
    "(Note from Janus itself, not from the user: this has taken more than one step by now. If you can answer with what "
    "you have, answer. If more is needed, start a thread for it with start_thread, with what you found so far in its "
    "task, so this chat stays free and the user sees the steps.)"
)


def bigger_than_quick(steps: Sequence[tuple[Any, Any]]) -> str | None:
    """What the main chat's model is told once its reply takes several rounds of tools without starting a thread.

    A model that skips the thinking in the main chat's prompt is caught here.
    """
    if count_tool_rounds(list(steps)) < QUICK_ROUNDS:
        return None
    if any(getattr(action, "tool", None) in (START_THREAD_TOOL_NAME, SEND_TO_THREAD_TOOL_NAME) for action, _ in steps):
        return None
    return _BIGGER_NOTE


def build_thread_tools(context: ToolContext) -> list[BaseTool]:
    """Build the thread tools for one message in the main chat or in a thread (``context.conversation_id``)."""
    chat = _conversation(context)
    if chat is not None and chat.parent_id is not None:
        return _build_own_tools(context, chat.id)
    return _build_main_tools(context)


def _build_main_tools(context: ToolContext) -> list[BaseTool]:  # noqa: C901
    user_id, main_id = context.user.id, context.conversation_id
    started: list[int] = []
    passed_on: list[int] = []

    @tool(START_THREAD_TOOL_NAME)
    def start_thread(
        title: str,
        task: str,
        approach: str = "",
        steps: list[str] | None = None,
        todo_id: int | None = None,
        topic_id: int | None = None,
    ) -> dict[str, Any]:
        """Start a thread that works on one task by itself while this chat stays free.

        The thread knows nothing of this chat: write in ``task`` everything it needs (goal, dates, names, wishes,
        what the result should look like; at most 4000 characters), in the user's language. ``title`` is a short
        line for the thread's card. Always give ``approach``, how you will go about it and why in one or two
        sentences, and ``steps``, the work in order, each a few words (at most 12); the user sees both and watches
        the steps being ticked off. ``todo_id`` links it to the user's open local task it is about, if there is one:
        both close together. ``topic_id`` puts it under the user's topic it is about, if there is one. It starts
        working at once; the user sees its card here. At most four per message.
        """
        if main_id is None:
            raise PermissionError("threads can only be started from the main chat")
        if len(started) >= MAX_THREADS_PER_TURN:
            raise ValueError(f"at most {MAX_THREADS_PER_TURN} threads can be started per message")
        thread = run_isolated_tool_mutation(
            context,
            ChatThreadService,
            lambda service: service.start_by_janus(
                user_id,
                main_id,
                title=title,
                brief=task,
                approach=approach,
                steps=steps or [],
                todo_id=todo_id,
                topic_id=topic_id,
            ),
        )
        started.append(thread.id)
        event_logger.log(
            models.EventType.INFO,
            _LOG_SOURCE,
            "Janus started a thread",
            {"user_id": user_id, "conversation_id": thread.id},
            user_id=user_id,
        )
        return {"thread_id": thread.id, "title": thread.title, "status": "started"}

    @tool(READ_THREAD_TOOL_NAME)
    def read_thread(thread_id: int) -> dict[str, Any]:
        """Read the newest messages of one of the user's threads, by its ``thread_id``."""
        return ChatThreadService(context.db).read(user_id, thread_id)

    @tool(SEND_TO_THREAD_TOOL_NAME)
    def send_to_thread(thread_id: int, words: str) -> dict[str, Any]:
        """Pass a part of the user's newest message on to the thread it is about; the thread answers it.

        ``words`` are whole sentences of that message, copied exactly: no summary, no words of yours. If the thread
        does not understand them without this chat, answer here instead or ask the user. A done thread opens again.
        ``waits_for_approval`` means the thread reads them only after the user decided on its approval card.
        """
        if main_id is None:
            raise PermissionError("only the main chat passes messages on")
        if len(passed_on) >= thread_handovers.MAX_PER_TURN:
            raise ValueError(f"at most {thread_handovers.MAX_PER_TURN} parts can be passed on per message")
        waits = live_chats.activities(user_id).get(thread_id) == "approval"
        row_id = run_isolated_tool_mutation(
            context,
            lambda db: db,
            lambda db: thread_handovers.hand_over(db, user_id, main_id, thread_id, words).id,
        )
        passed_on.append(row_id)
        status = "waits_for_approval" if waits else "passed_on"
        return {"handover_id": row_id, "thread_id": thread_id, "status": status}

    @tool(LINK_TODO_TOOL_NAME)
    def link_todo(thread_id: int, todo_id: int) -> dict[str, Any]:
        """Link a thread to the user's open local task it is about; both then close together."""
        return _link(context, thread_id, todo_id)

    @tool(SEARCH_HISTORY_TOOL_NAME)
    def search_history(query: str) -> dict[str, Any]:
        """Find finished work of any age: done threads and finished subjects of this chat, one line each.

        ``query`` is a few words that the work was about (a name, a thing, a place); a line matches when it or its
        original messages have one of them. Use it when the user refers to something that is not in the messages
        and lines you were given. ``open_history`` shows the original of a line. For mail, documents and facts
        about the user, use the mail, knowledge and memory tools instead.
        """
        rows = chat_episodes.search(context.db, user_id, query)
        if context.turn_trace is not None:
            for row in rows:
                context.turn_trace.looked_up(TurnSource("history", row.id, row.title or "", row.conversation_id))
        return {"finished_work": [chat_episodes.describe(row) for row in rows]}

    @tool(OPEN_HISTORY_TOOL_NAME)
    def open_history(memory_id: int) -> dict[str, Any]:
        """Read the original messages of one line of finished work, by its ``memory_id``.

        For a thread these are its newest messages; send_to_thread with its ``thread_id`` opens it again when the
        user wants to go on with it.
        """
        return chat_episodes.open_original(context.db, user_id, memory_id, utcnow())

    return [start_thread, read_thread, send_to_thread, link_todo, search_history, open_history]


def _build_own_tools(context: ToolContext, thread_id: int) -> list[BaseTool]:
    """The tools a thread has about itself."""

    @tool(FINISH_THREAD_TOOL_NAME)
    def finish_thread(todo_done: bool = False) -> dict[str, Any]:
        """Mark this thread as done with the reply you are writing: nothing is left to do, to ask or to decide here.

        ``todo_done``: the linked task itself is achieved; it is ticked off too. A reply that shows a question or a
        mail card keeps the thread open.
        """

        def check(db: Session) -> None:  # in a session of its own, which sees what this reply just changed
            thread = thread_handovers.owned_thread(db, context.user.id, thread_id)
            thread_todos.check_can_finish(db, thread, todo_done=todo_done)

        run_isolated_tool_mutation(context, lambda db: db, check)
        return {"status": "done_after_this_reply"}

    @tool(UPDATE_STEPS_TOOL_NAME)
    def update_steps(done: int, steps: list[str] | None = None, approach: str | None = None) -> dict[str, Any]:
        """Show the user where the work stands: ``done`` is how many steps are finished, counted from the first.

        Call it each time a step is finished. The next step then shows as the one you work on. ``steps`` writes the
        whole list anew, finished ones first, each a few words (at most 12); give it with ``approach`` (how you go
        about it, one or two sentences) when there is no list yet or the work turns out differently.
        """

        def write(db: Session) -> work_steps.WorkSteps:
            thread = thread_handovers.owned_thread(db, context.user.id, thread_id)
            return work_steps.update(db, thread, done=done, steps=steps, approach=approach)

        work = run_isolated_tool_mutation(context, lambda db: db, write)
        return {"done": work["done"], "of": len(work["steps"])}

    @tool(LINK_TODO_TOOL_NAME)
    def link_todo(todo_id: int) -> dict[str, Any]:
        """Link this thread to the user's open local task it is about; both then close together."""
        return _link(context, thread_id, todo_id)

    return [update_steps, finish_thread, link_todo]


def _link(context: ToolContext, thread_id: int, todo_id: int) -> dict[str, Any]:
    def link(db: Session) -> None:
        thread_todos.link(db, thread_handovers.owned_thread(db, context.user.id, thread_id), todo_id)

    run_isolated_tool_mutation(context, lambda db: db, link)
    return {"thread_id": thread_id, "todo_id": todo_id, "status": "linked"}


def _conversation(context: ToolContext) -> models.Conversation | None:
    if context.conversation_id is None:
        return None
    conversation = models.Conversation
    return (
        context.db.query(conversation)
        .filter(conversation.id == context.conversation_id, conversation.user_id == context.user.id)
        .first()
    )


def _in_main_chat_or_thread(context: ToolBuildContext) -> bool:
    chat = _conversation(context.tool_context) if context.task_mode == "chat" else None
    return chat is not None and (chat.is_main or chat.parent_id is not None)


THREADS_ENTRY = ToolRegistryEntry(
    id=THREADS_TOOL_ID,
    display_name="Threads",
    description="Start threads from your main chat for bigger tasks, show their steps, pass on what you say.",
    required_capabilities=(),
    # Creates a chat of the user's own; what the thread then does asks for its own approvals.
    operation="write",
    risk_level="low",
    confirmation="recommended",
    docs_ref="tools.md#threads",
    builder=lambda context: build_thread_tools(context.tool_context),
    enabled_when=_in_main_chat_or_thread,
    reads_untrusted_content=True,
)

__all__ = [
    "FINISH_THREAD_TOOL_NAME",
    "LINK_TODO_TOOL_NAME",
    "OPEN_HISTORY_TOOL_NAME",
    "READ_THREAD_TOOL_NAME",
    "SEARCH_HISTORY_TOOL_NAME",
    "SEND_TO_THREAD_TOOL_NAME",
    "START_THREAD_TOOL_NAME",
    "THREADS_ENTRY",
    "THREADS_TOOL_ID",
    "UPDATE_STEPS_TOOL_NAME",
    "bigger_than_quick",
    "build_thread_tools",
]
