"""Tests for the synchronous, human-absent agent tool loop (JAN-192)."""

from types import SimpleNamespace

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from pydantic import Field

from janus.agent_task_runner import (
    AGENT_TASK_MAX_SECONDS,
    AGENT_TOOL_RESULT_MAX_CHARS,
    AgentTaskLimitError,
    run_agent_task,
    summarize_intermediate_steps,
)
from janus.services import agent_loop


def test_summarize_intermediate_steps_records_tool_names_and_truncated_results():
    """The stored trace answers "which tools ran" without unbounded tool output."""
    steps = [
        (SimpleNamespace(tool="list_recent_events"), "three events"),
        (SimpleNamespace(tool="get_current_time"), "x" * (AGENT_TOOL_RESULT_MAX_CHARS + 200)),
    ]

    calls = summarize_intermediate_steps(steps)

    assert [call.tool for call in calls] == ["list_recent_events", "get_current_time"]
    assert calls[0].result == "three events"
    assert len(calls[1].result) <= AGENT_TOOL_RESULT_MAX_CHARS
    assert calls[1].result.endswith("…")


def test_summarize_intermediate_steps_renders_record_list_observations():
    """Most Janus tools return list[dict] records, not text content blocks.

    Reusing the provider's content-block coercion alone would flatten those to
    an empty string, making the trace silently blank for exactly the tools a
    trigger actually calls.
    """
    steps = [(SimpleNamespace(tool="list_calendar_events"), [{"title": "Standup", "start": "09:00"}])]

    (call,) = summarize_intermediate_steps(steps)

    assert call.tool == "list_calendar_events"
    assert "Standup" in call.result


def test_summarize_intermediate_steps_skips_malformed_entries():
    """A provider returning an unexpected shape must not crash the whole run."""
    assert summarize_intermediate_steps(None) == ()
    assert summarize_intermediate_steps("not a list") == ()
    assert summarize_intermediate_steps([("only-one",), (SimpleNamespace(tool="  "), "x")]) == ()


def test_summarize_intermediate_steps_never_records_tool_arguments():
    """Tool arguments are model-authored and may restate hidden input (JAN-185's rule)."""
    steps = [(SimpleNamespace(tool="list_recent_events", tool_input={"secret": "do-not-leak"}), "ok")]

    assert "do-not-leak" not in str(summarize_intermediate_steps(steps))


class _Scripted(FakeMessagesListChatModel):
    """Plays its messages in order; counts how often it was asked."""

    asked: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.asked.append(messages)
        return super()._generate(messages, *args, **kwargs)


@tool
def get_current_time() -> str:
    """Tell the time."""
    return "08:30"


@tool
def note(text: str) -> str:
    """Write a note."""
    return f"noted {text}"


def _asks(*names: str) -> AIMessage:
    calls = [
        {"name": name, "args": {"text": "x"} if name == "note" else {}, "id": f"{name}-{n}"}
        for n, name in enumerate(names)
    ]
    return AIMessage(content="", tool_calls=calls)


def test_run_agent_task_raises_instead_of_swallowing_provider_failures():
    """An automation must never be able to report success for work that did not run.

    Chat yields an in-band ``[Error during chat]`` string; a human-absent run
    must not, because the caller would store it as a completed result.
    """

    class Boom:
        def bind_tools(self, _tools):
            raise RuntimeError("provider unreachable")

    with pytest.raises(RuntimeError, match="provider unreachable"):
        run_agent_task(Boom(), "system", [], "do the thing")


def test_run_agent_task_fails_a_run_that_used_every_allowed_round_without_an_answer():
    """Nothing stands in for an answer that never came: the run fails, with what it did named."""
    model = _Scripted(responses=[_asks("get_current_time")] * 5)

    with pytest.raises(AgentTaskLimitError, match=r"stopped at its limit after 3 tool call\(s\)"):
        run_agent_task(model, "system", [get_current_time], "do the thing", max_iterations=3)

    assert len(model.asked) == 3


def test_run_agent_task_bounds_wall_clock_time_not_just_iterations(monkeypatch):
    """A single round against a slow local model has no inherent time limit, so the default caps time too.

    The worker renews its lease while a run works (``trigger_lease.lease_heartbeat``),
    but the default still stays under the 300s lease as a second line of defence.
    """
    clock = iter(range(0, 10_000, 50))
    monkeypatch.setattr(agent_loop.time, "monotonic", lambda: next(clock))
    model = _Scripted(responses=[_asks("get_current_time")] * 50)

    with pytest.raises(AgentTaskLimitError):
        run_agent_task(model, "system", [get_current_time], "do the thing", max_iterations=None)

    assert 1 <= len(model.asked) <= AGENT_TASK_MAX_SECONDS / 50
    assert AGENT_TASK_MAX_SECONDS < 300, "must stay under DurableTriggerWorker's default lease"


def test_run_agent_task_returns_the_answer_and_the_trace():
    """The loop hands back what the model said and what actually ran; the model reads each tool's answer."""
    model = _Scripted(responses=[_asks("get_current_time"), AIMessage(content=" all quiet ")])

    result = run_agent_task(model, "system prompt", [get_current_time], "check the day", max_iterations=3)

    assert result.output == "all quiet"
    assert [(call.tool, call.result) for call in result.tool_calls] == [("get_current_time", "08:30")]
    first, second = model.asked
    assert [message.type for message in first] == ["system", "human"]  # no history: a run is self-contained
    assert [message.type for message in second] == ["system", "human", "ai", "tool"]
    assert second[-1].content == "08:30"


def test_an_answer_in_content_blocks_is_stored_as_its_text():
    """Anthropic-style providers answer with blocks; thinking is not part of the result."""
    blocks = [
        {"type": "thinking", "thinking": "hm"},
        {"type": "text", "text": "part one "},
        {"type": "text", "text": "part two"},
    ]
    model = _Scripted(responses=[AIMessage(content=blocks)])

    assert run_agent_task(model, "system", [], "say it").output == "part one part two"


def test_parallel_tool_calls_of_one_round_count_once_against_the_iteration_cap():
    """One model turn may call several tools; those calls are one iteration, not several.

    Counting calls used to fail mail runs that recorded priority, reminder, topic, and
    suggestion in one turn and then finished well within the cap.
    """
    model = _Scripted(responses=[_asks("note", "note", "note", "get_current_time"), AIMessage(content="Recorded.")])

    result = run_agent_task(model, "system", [note, get_current_time], "process the mail", max_iterations=2)

    assert result.output == "Recorded."
    assert [call.tool for call in result.tool_calls] == ["note", "note", "note", "get_current_time"]
    assert [message.type for message in model.asked[1]] == ["system", "human", "ai", "tool", "tool", "tool", "tool"]


def test_run_agent_task_without_limits_runs_until_the_model_answers():
    """A definition whose limits are switched off runs uncapped: no iteration or time bound."""
    model = _Scripted(responses=[*[_asks("get_current_time")] * 40, AIMessage(content="long but done")])

    result = run_agent_task(model, "system", [get_current_time], "dig deep", max_iterations=None, max_seconds=None)

    assert result.output == "long but done"
    assert len(result.tool_calls) == 40


def test_a_tool_the_model_invents_is_answered_not_run():
    """The model reads that the tool does not exist and can go on."""
    model = _Scripted(responses=[_asks("delete_everything"), AIMessage(content="I cannot do that.")])

    result = run_agent_task(model, "system", [get_current_time], "clean up")

    assert result.tool_calls[0].result == "delete_everything is not a valid tool, try one of [get_current_time]."
    assert result.output == "I cannot do that."
