"""The tool-calling loop of chat and unattended runs (``services/agent_loop.py``)."""

import asyncio
import threading
import time

import pytest
from langchain_core.callbacks import Callbacks
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool

from janus.services.agent_events import AGENT_PROMPT
from janus.services.agent_loop import AgentLoop, ToolCallAction, format_to_tool_messages


class _Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def _asks(*names: str) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": {}, "id": f"{name}-{n}"} for n, name in enumerate(names)]
    )


def _events(loop: AgentLoop) -> list[dict]:
    async def collect():
        inputs = {"input": [HumanMessage(content="go")], "history": [], "system_prompt": "sys"}
        return [event async for event in loop.astream_events(inputs, version="v2")]

    return asyncio.run(collect())


def test_tools_the_model_asks_for_at_once_never_run_side_by_side():
    """They share the reply's database session, which two threads must never use at the same time."""
    running, overlaps = [], []
    guard = threading.Lock()

    def work() -> str:
        with guard:
            running.append(1)
            overlaps.append(len(running))
        time.sleep(0.05)
        with guard:
            running.pop()
        return "ok"

    @tool
    def first() -> str:
        """First."""
        return work()

    @tool
    def second() -> str:
        """Second."""
        return work()

    model = _Scripted(responses=[_asks("first", "second", "first"), AIMessage(content="done")])

    events = _events(AgentLoop(model, [first, second], AGENT_PROMPT, max_steps=5))

    assert overlaps == [1, 1, 1]
    kinds = [(event["event"], event["name"]) for event in events if event["event"].startswith("on_tool")]
    assert kinds == [
        ("on_tool_start", "first"),
        ("on_tool_end", "first"),
        ("on_tool_start", "second"),
        ("on_tool_end", "second"),
        ("on_tool_start", "first"),
        ("on_tool_end", "first"),
    ]
    result = events[-1]["data"]["output"]
    assert (result.output, result.limit_reached, len(result.steps)) == ("done", False, 3)


def test_a_tool_that_raises_is_told_and_ends_the_loop():
    """The client sees the call fail; the caller decides what the user reads."""

    @tool
    def broken() -> str:
        """Break."""
        raise RuntimeError("no luck")

    model = _Scripted(responses=[_asks("broken"), AIMessage(content="never")])
    seen: list[dict] = []

    async def collect():
        inputs = {"input": [HumanMessage(content="go")], "history": [], "system_prompt": "sys"}
        async for event in AgentLoop(model, [broken], AGENT_PROMPT, max_steps=5).astream_events(inputs):
            seen.append(event)

    with pytest.raises(RuntimeError, match="no luck"):
        asyncio.run(collect())
    assert (seen[-1]["event"], str(seen[-1]["data"]["error"])) == ("on_tool_error", "no luck")


def test_the_loop_says_when_it_ran_out_of_rounds_instead_of_answering():
    """No placeholder text stands in for an answer."""

    @tool
    def look() -> str:
        """Look."""
        return "nothing"

    events = _events(AgentLoop(_Scripted(responses=[_asks("look")] * 9), [look], AGENT_PROMPT, max_steps=2))

    result = events[-1]["data"]["output"]
    assert (result.output, result.limit_reached, len(result.steps)) == ("", True, 2)


def test_the_calls_of_one_round_follow_their_one_model_message():
    """The model reads its own message once, then an answer per call, matched by the call's id."""
    asked = _asks("a", "b")
    steps = [
        (ToolCallAction("a", {}, "a-0", (asked,)), "one"),
        (ToolCallAction("b", {}, "b-1", (asked,)), {"n": 2}),
    ]

    messages = format_to_tool_messages(steps)

    assert messages[0] is asked
    assert [(m.type, m.tool_call_id, m.content) for m in messages[1:]] == [
        ("tool", "a-0", "one"),
        ("tool", "b-1", '{"n": 2}'),
    ]


def test_a_call_with_broken_arguments_is_told_to_the_model_and_is_no_answer():
    """Arguments that are no JSON arrive as invalid calls; taken as the answer, they would end the work undone."""
    ran = []

    @tool
    def save(text: str) -> str:
        """Save a text."""
        ran.append(text)
        return "saved"

    broken = AIMessage(
        content="", invalid_tool_calls=[{"name": "save", "args": '{"text": ', "id": "c1", "error": "cut off"}]
    )
    again = AIMessage(content="", tool_calls=[{"name": "save", "args": {"text": "hello"}, "id": "c2"}])
    model = _Scripted(responses=[broken, again, AIMessage(content="Done.")])
    inputs = {"input": [HumanMessage(content="go")], "history": [], "system_prompt": "sys"}

    result = AgentLoop(model, [save], AGENT_PROMPT, max_steps=5).invoke(inputs)

    assert result.output == "Done." and ran == ["hello"]
    assert "not valid JSON" in result.steps[0][1]
    streamed = _events(
        AgentLoop(_Scripted(responses=[broken, AIMessage(content="Done.")]), [save], AGENT_PROMPT, max_steps=5)
    )
    assert streamed[-1]["data"]["output"].output == "Done."
    assert [event["data"]["output"] for event in streamed if event["event"] == "on_tool_end"][0].startswith(
        "The arguments"
    )


def test_a_tool_runs_under_the_id_its_events_carry():
    """The approval gate inside a tool asks the user only once the start event of its own run id went out."""
    seen = []

    @tool
    def work(callbacks: Callbacks = None) -> str:
        """Do the work."""
        seen.append(str(callbacks.parent_run_id))
        return "ok"

    events = _events(
        AgentLoop(_Scripted(responses=[_asks("work"), AIMessage(content="Done.")]), [work], AGENT_PROMPT, max_steps=3)
    )

    started = [event["run_id"] for event in events if event["event"] == "on_tool_start"]
    assert seen == started and len(started) == 1
