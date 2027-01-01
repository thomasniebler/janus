"""The tool-calling loop of the one Janus agent, for chat and for unattended runs.

One round is one model call: the model either answers, which ends the loop, or asks for tools, which are run and
whose results it reads in the next round. :class:`AgentLoop` bounds the rounds (and, for a run, the seconds), says
so when it had to stop there (:class:`AgentResult.limit_reached`) instead of inventing an answer, and offers both
surfaces the same loop:

* :meth:`AgentLoop.astream_events` for chat: the model's text as it is written and each tool call as it starts
  and ends, as events shaped like LangChain's ``astream_events`` (``on_chat_model_*``, ``on_tool_*``), which
  ``services/plan_step_events.py`` and ``services/tool_call_events.py`` read.
* :meth:`AgentLoop.invoke` for unattended runs: synchronous, returning the answer with its steps.

**Tools of one round run one after the other.** Every tool of a reply works on the same database session
(``ToolContext.db``), and a session must never be used by two threads at once, so several calls the model asks for
in one message are not run side by side.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import BaseTool

from janus.services import tool_call_scope
from janus.services.llm_messages import message_text

#: The name of the loop's own closing event (``on_chain_end`` without parents).
LOOP_NAME = "AgentLoop"


@dataclass(frozen=True)
class ToolCallAction:
    """One tool call the model asked for."""

    tool: str
    tool_input: Any
    tool_call_id: str
    #: The model message that asked; the calls of one round share it.
    message_log: tuple[AIMessage, ...] = ()
    #: Why the call cannot run (its arguments were no valid JSON); the model reads this instead of a result.
    refused: str = ""


#: A call and what the tool answered.
Step = tuple[ToolCallAction, Any]
#: Turns the steps so far into the messages the model reads after the user's message.
MessageFormatter = Callable[[Sequence[Step]], list[BaseMessage]]


def _tool_message(action: ToolCallAction, observation: Any) -> ToolMessage:
    if isinstance(observation, str):
        content = observation
    else:
        try:
            content = json.dumps(observation, ensure_ascii=False)
        except (TypeError, ValueError):
            content = str(observation)
    return ToolMessage(tool_call_id=action.tool_call_id, content=content, additional_kwargs={"name": action.tool})


def format_to_tool_messages(steps: Sequence[Step]) -> list[BaseMessage]:
    """The steps as messages: each round's model message once, then one tool message per call."""
    messages: list[BaseMessage] = []
    seen: set[int] = set()
    for action, observation in steps:
        for asked in action.message_log:
            if id(asked) not in seen:
                seen.add(id(asked))
                messages.append(asked)
        messages.append(_tool_message(action, observation))
    return messages


@dataclass
class AgentResult:
    """How a loop ended."""

    output: str = ""
    steps: list[Step] = field(default_factory=list)
    #: The rounds or the time ran out before the model answered.
    limit_reached: bool = False


class LoopObserver(Protocol):
    """Is told what :meth:`AgentLoop.invoke` does while it does it; it must not raise."""

    def said(self, text: str) -> None:
        """The model wrote ``text`` in one round: a note beside its tool calls, or the answer."""

    def tool_started(self, action: ToolCallAction) -> None:
        """The call is about to run."""

    def tool_finished(self, action: ToolCallAction, output: Any, *, failed: bool = False) -> None:
        """The call answered ``output``, or raised it when ``failed``."""


def _actions(message: AIMessage) -> list[ToolCallAction]:
    actions = []
    for call in message.tool_calls:
        args = call.get("args") or {}
        # A tool with one unnamed string argument gets it bare.
        tool_input = args["__arg1"] if set(args) == {"__arg1"} else args
        actions.append(ToolCallAction(call["name"], tool_input, call.get("id") or uuid.uuid4().hex, (message,)))
    for broken in message.invalid_tool_calls:
        why = f"The arguments of this call were not valid JSON ({broken.get('error') or 'no detail'}). Call it again."
        call_id = broken.get("id") or uuid.uuid4().hex
        actions.append(ToolCallAction(broken.get("name") or "", {}, call_id, (message,), refused=why))
    return actions


class AgentLoop:
    """Runs one objective: model, tools, model, until the model answers or a limit is reached."""

    def __init__(
        self,
        llm: Any,
        tools: Sequence[BaseTool],
        prompt: ChatPromptTemplate,
        *,
        message_formatter: MessageFormatter = format_to_tool_messages,
        max_steps: int | None,
        max_seconds: float | None = None,
    ) -> None:
        """``llm`` is bound to ``tools`` anew before every round, so a model that grows its tools can do so."""
        self._llm = llm
        self._tools = list(tools)
        self._by_name = {tool.name: tool for tool in self._tools}
        self._prompt = prompt
        self._format = message_formatter
        self._max_steps = max_steps
        self._max_seconds = max_seconds

    def _messages(self, inputs: dict[str, Any], steps: Sequence[Step]) -> list[BaseMessage]:
        return self._prompt.format_messages(**inputs, agent_scratchpad=self._format(list(steps)))

    def _out_of_budget(self, rounds: int, started: float) -> bool:
        if self._max_steps is not None and rounds >= self._max_steps:
            return True
        return self._max_seconds is not None and time.monotonic() - started >= self._max_seconds

    def _refusal(self, action: ToolCallAction) -> str | None:
        """What the model reads in place of a result when the call cannot run, else ``None``."""
        if action.refused:
            return action.refused
        if action.tool not in self._by_name:
            return f"{action.tool} is not a valid tool, try one of [{', '.join(self._by_name)}]."
        return None

    def _run_observed(self, action: ToolCallAction, observer: LoopObserver | None) -> Any:
        if observer is not None:
            observer.tool_started(action)
        refusal = self._refusal(action)
        try:
            observation = self._by_name[action.tool].invoke(action.tool_input) if refusal is None else refusal
        except Exception as error:
            if observer is not None:
                observer.tool_finished(action, str(error), failed=True)
            raise
        if observer is not None:
            observer.tool_finished(action, observation)
        return observation

    def invoke(self, inputs: dict[str, Any], observer: LoopObserver | None = None) -> AgentResult:
        """Run to the end on the calling thread, telling ``observer`` each text and tool call as it happens."""
        result, started, rounds = AgentResult(), time.monotonic(), 0
        while not self._out_of_budget(rounds, started):
            rounds += 1
            message = self._llm.bind_tools(self._tools).invoke(self._messages(inputs, result.steps))
            actions = _actions(message)
            if observer is not None:
                observer.said(message_text(message))
            if not actions:
                result.output = message_text(message)
                return result
            for action in actions:
                result.steps.append((action, self._run_observed(action, observer)))
        result.limit_reached = True
        return result

    async def astream_events(self, inputs: dict[str, Any], *, version: str = "v2") -> AsyncIterator[dict[str, Any]]:
        """Run on the event loop and tell what happens; the last event carries the :class:`AgentResult`."""
        del version  # the shape is fixed; the argument keeps the call the same as LangChain's
        result, started, rounds = AgentResult(), time.monotonic(), 0
        while not self._out_of_budget(rounds, started):
            rounds += 1
            model_run = uuid.uuid4().hex
            yield _event("on_chat_model_start", "ChatModel", model_run)
            message = None
            async for chunk in self._llm.bind_tools(self._tools).astream(self._messages(inputs, result.steps)):
                message = chunk if message is None else message + chunk
                yield _event("on_chat_model_stream", "ChatModel", model_run, chunk=chunk)
            if message is None:
                message = AIMessage(content="")
            yield _event("on_chat_model_end", "ChatModel", model_run, output=message)
            actions = _actions(message)
            if not actions:
                result.output = message_text(message)
                break
            for action in actions:
                # The tool's own run carries the id of its events: the approval gate inside the tool waits for
                # the start event of exactly that id before it asks the user.
                call_uuid = uuid.uuid4()
                call_run = str(call_uuid)
                yield _event("on_tool_start", action.tool, call_run, input=action.tool_input)
                refusal = self._refusal(action)
                try:
                    if refusal is None:
                        with tool_call_scope.during_call(call_run):
                            observation = await self._by_name[action.tool].ainvoke(
                                action.tool_input, config={"run_id": call_uuid}
                            )
                    else:
                        observation = refusal
                except Exception as error:
                    yield _event("on_tool_error", action.tool, call_run, error=error)
                    raise
                yield _event("on_tool_end", action.tool, call_run, output=observation)
                result.steps.append((action, observation))
        else:
            result.limit_reached = True
        yield _event("on_chain_end", LOOP_NAME, uuid.uuid4().hex, output=result)


def _event(kind: str, name: str, run_id: str, **data: Any) -> dict[str, Any]:
    return {"event": kind, "name": name, "run_id": run_id, "parent_ids": [], "data": data}


__all__ = [
    "LOOP_NAME",
    "AgentLoop",
    "AgentResult",
    "LoopObserver",
    "MessageFormatter",
    "Step",
    "ToolCallAction",
    "format_to_tool_messages",
]
