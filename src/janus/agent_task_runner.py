"""Synchronous, human-absent agent tool-calling loop (JAN-192).

This is the non-streaming sibling of ``chat_replies.ChatReplies.stream_agent_chat``: both run the same
:class:`~janus.services.agent_loop.AgentLoop` with the same prompt scaffold. Chat streams it on the event loop; a
background worker runs it to the end on its own thread.

Three things differ from chat, all because no human is watching:

* the rounds and the seconds are capped for the run (``AGENT_TASK_MAX_ITERATIONS``, ``AGENT_TASK_MAX_SECONDS``),
  and a run that ends at a cap is a failure, not a reply that pauses,
* the trace of tools that actually ran is returned, so the caller can persist
  "what did this automation do" instead of only its final answer, and
* failures are *raised*, never swallowed into an in-band error string the way
  chat yields ``[Error during chat]`` -- an automation must not be able to
  report success for work that did not happen.

This module performs no authorization. ``tools`` must already be an
authorized, confirmation-gated toolset from
``RuntimeAdapter.prepare_step(...).tools``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from langchain_core.language_models import BaseLanguageModel
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import BaseTool

from janus.services.agent_loop import AgentLoop, LoopObserver

#: Default bound on tool-calling rounds for one human-absent agent task. A
#: trigger definition may set its own, or switch it off (``max_tool_calls``).
AGENT_TASK_MAX_ITERATIONS = 8

#: Default wall-clock bound for one human-absent agent task, in seconds; a
#: trigger definition may set its own, or switch it off (``max_run_seconds``).
#:
#: An iteration cap alone is not enough: a single round against a slow local
#: model has no inherent time limit. A run longer than the trigger worker's
#: claim lease is safe only because the worker renews the lease while the run
#: works (``trigger_lease.lease_heartbeat``); the lease no longer bounds this.
AGENT_TASK_MAX_SECONDS = 180.0

#: Upper bound on how much of one tool's output is kept in the recorded trace.
#: The trace is persisted into plan state and shown to humans and to the model,
#: so a tool returning a large payload must not bloat either surface.
AGENT_TOOL_RESULT_MAX_CHARS = 500


class AgentTaskLimitError(RuntimeError):
    """Raised when an agent task hit its iteration or time ceiling unfinished."""


def count_tool_rounds(steps: object) -> int:
    """Count the model turns that called tools; parallel calls of one turn share its message log."""
    if not isinstance(steps, list):
        return 0
    rounds: set[int] = set()
    for index, step in enumerate(steps):
        if not isinstance(step, (tuple, list)) or len(step) != 2:
            continue
        message_log = getattr(step[0], "message_log", None)
        rounds.add(id(message_log[0]) if message_log else -1 - index)
    return len(rounds)


@dataclass(frozen=True)
class AgentToolCall:
    """One tool invocation recorded from a synchronous agent task run."""

    tool: str
    result: str


@dataclass(frozen=True)
class AgentTaskRun:
    """The outcome of one synchronous, human-absent agent task run."""

    output: str
    tool_calls: tuple[AgentToolCall, ...] = ()


def _render_observation(observation: object) -> str:
    """Render one tool's return value as truncated text for the trace.

    A tool answers with text, with text content blocks (MCP tools), or, like most Janus tools, with records:
    those are shown as they print, which keeps the trace informative instead of blank.
    """
    if isinstance(observation, str):
        rendered = observation
    elif (
        isinstance(observation, list)
        and observation
        and all(
            isinstance(item, str) or (isinstance(item, dict) and item.get("type") == "text") for item in observation
        )
    ):
        rendered = "".join(item if isinstance(item, str) else str(item.get("text") or "") for item in observation)
    else:
        rendered = "" if observation is None else str(observation)
    rendered = rendered.strip()
    if len(rendered) > AGENT_TOOL_RESULT_MAX_CHARS:
        rendered = rendered[: AGENT_TOOL_RESULT_MAX_CHARS - 1].rstrip() + "…"
    return rendered


def summarize_intermediate_steps(steps: object) -> tuple[AgentToolCall, ...]:
    """Convert the loop's steps into a compact, storable trace.

    Only the tool name and a truncated rendering of its observation are kept.
    Tool *arguments* are deliberately excluded: they are model-authored and may
    restate content the caller is not allowed to surface (for example a trigger
    payload's contents), whereas the tool name plus its outcome is exactly the
    "what did this automation actually do" signal JAN-192 needs.
    """
    if not isinstance(steps, list):
        return ()
    calls: list[AgentToolCall] = []
    for step in steps:
        if not isinstance(step, (tuple, list)) or len(step) != 2:
            continue
        action, observation = step
        tool_name = getattr(action, "tool", None)
        if not isinstance(tool_name, str) or not tool_name.strip():
            continue
        calls.append(AgentToolCall(tool=tool_name.strip(), result=_render_observation(observation)))
    return tuple(calls)


def run_agent_task(
    llm: BaseLanguageModel,
    system_prompt: str,
    tools: Sequence[BaseTool],
    objective: str,
    *,
    max_iterations: int | None = AGENT_TASK_MAX_ITERATIONS,
    max_seconds: float | None = AGENT_TASK_MAX_SECONDS,
    observer: LoopObserver | None = None,
) -> AgentTaskRun:
    """Run one objective to completion with a bounded synchronous tool loop.

    ``None`` for ``max_iterations`` or ``max_seconds`` lifts that bound; only
    a definition whose owner switched its limits off passes it. ``observer``
    is told each text and tool call as it happens.

    Raises:
        AgentTaskLimitError: when the run hit its iteration or time ceiling
            instead of finishing, so that nothing is persisted and displayed
            as though it were a real answer.
        Exception: whatever the provider or a tool raises. The caller owns
            turning that into a recorded failure; silently returning a "failed"
            string here would let an automation report success for work that
            never happened.
    """
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "{system_prompt}"),
            MessagesPlaceholder("history"),
            ("human", "{input}"),
            MessagesPlaceholder("agent_scratchpad"),
        ]
    )
    loop = AgentLoop(llm, list(tools), prompt, max_steps=max_iterations, max_seconds=max_seconds)
    result = loop.invoke({"input": objective, "history": [], "system_prompt": system_prompt}, observer)
    output = result.output.strip()
    tool_calls = summarize_intermediate_steps(result.steps)
    if result.limit_reached:
        raise AgentTaskLimitError(
            f"agent task stopped at its limit after {len(tool_calls)} tool call(s) "
            f"(max_iterations={max_iterations}, max_seconds={max_seconds}) without producing an answer"
        )
    return AgentTaskRun(output=output, tool_calls=tool_calls)


__all__ = [
    "AGENT_TASK_MAX_ITERATIONS",
    "AGENT_TASK_MAX_SECONDS",
    "AGENT_TOOL_RESULT_MAX_CHARS",
    "AgentTaskLimitError",
    "AgentTaskRun",
    "AgentToolCall",
    "count_tool_rounds",
    "run_agent_task",
    "summarize_intermediate_steps",
]
