"""Threads of the main chat: start one for a task, and read what was said in one.

The entry exists only in the user's main chat, so a thread cannot start threads and an unattended run gets
neither tool. ``start_thread`` creates a chat of the user's own and hands Janus's task to it; the thread works with
the same tools and asks for the same approvals as any chat. It is in
``injection_guard.INJECTION_ESCALATED_TOOL_NAMES``: after a suspected prompt injection it starts nothing, because
the thread would carry the injected task on with a clean trace. ``read_thread`` returns outside text (a thread may
quote mail or web pages), so its answer is scanned and marked like any untrusted read.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool

from janus import event_logger, models
from janus.agent_toolboxes.shared import ToolContext, run_isolated_tool_mutation
from janus.services.chat_threads import MAX_THREADS_PER_TURN, ChatThreadService
from janus.tool_registry import ToolBuildContext, ToolRegistryEntry

THREADS_TOOL_ID = "threads"
START_THREAD_TOOL_NAME = "start_thread"
READ_THREAD_TOOL_NAME = "read_thread"
_LOG_SOURCE = "ChatThreads"


def build_thread_tools(context: ToolContext) -> list[BaseTool]:
    """Build the thread tools for one message in the main chat ``context.conversation_id``."""
    user_id, main_id = context.user.id, context.conversation_id
    started: list[int] = []

    @tool(START_THREAD_TOOL_NAME)
    def start_thread(title: str, task: str) -> dict[str, Any]:
        """Start a thread that works on one task by itself while this chat stays free.

        The thread knows nothing of this chat: write in ``task`` everything it needs (goal, dates, names, wishes,
        what the result should look like; at most 4000 characters), in the user's language. ``title`` is a short
        line for the thread's card. It starts working at once; the user sees its card here. At most four per message.
        """
        if main_id is None:
            raise PermissionError("threads can only be started from the main chat")
        if len(started) >= MAX_THREADS_PER_TURN:
            raise ValueError(f"at most {MAX_THREADS_PER_TURN} threads can be started per message")
        thread = run_isolated_tool_mutation(
            context,
            ChatThreadService,
            lambda service: service.start_by_janus(user_id, main_id, title=title, brief=task),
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

    return [start_thread, read_thread]


def _in_main_chat(context: ToolBuildContext) -> bool:
    tool_context = context.tool_context
    if context.task_mode != "chat" or tool_context.conversation_id is None:
        return False
    return ChatThreadService(tool_context.db).is_main_chat(tool_context.user.id, tool_context.conversation_id)


THREADS_ENTRY = ToolRegistryEntry(
    id=THREADS_TOOL_ID,
    display_name="Threads",
    description="Start threads from your main chat for longer tasks, and read what was said in them.",
    required_capabilities=(),
    # Creates a chat of the user's own; what the thread then does asks for its own approvals.
    operation="write",
    risk_level="low",
    confirmation="recommended",
    docs_ref="tools.md#threads",
    builder=lambda context: build_thread_tools(context.tool_context),
    enabled_when=_in_main_chat,
    reads_untrusted_content=True,
)

__all__ = [
    "READ_THREAD_TOOL_NAME",
    "START_THREAD_TOOL_NAME",
    "THREADS_ENTRY",
    "THREADS_TOOL_ID",
    "build_thread_tools",
]
