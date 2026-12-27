"""Stop and redirect a running /ws/chat turn, and the spoken-message note.

The fake chat model below behaves per test (``fake_llm.mode``): it streams and
then hangs until stopped, runs real prepared tools through LangChain, or reads
its scratchpad through the ``message_formatter`` chat hands it, the way the real
agent does at each step.
"""

import asyncio
import json
import threading
import time

import pytest
from langchain_classic.agents.output_parsers.tools import ToolAgentAction
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool

from janus import database as db_module
from janus import llm_service as llm_mod
from janus import models, security, tool_policy
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.runtime_adapter import ToolCallLog
from janus.services.llm_messages import HistoryTurn
from janus.services.tool_approval import TOOL_APPROVAL_PREFIX
from janus.services.tool_call_events import TOOL_EVENT_HANDLERS, TOOL_EVENT_PREFIX, ToolEventTracker
from janus.websocket import chat_turn_control
from janus.websocket.chat_turn_control import TurnControl, stoppable

# db, client and testing_session_local fixtures are provided by conftest.py


class FakeLLM:
    """What the fake chat model does, and what it was given."""

    def __init__(self) -> None:
        """Start as a model that answers ``Hi.``."""
        self.mode = "plain"
        self.tool_calls: list[tuple[str, dict]] = []
        self.seen: list[dict] = []


@pytest.fixture
def auth_client(client, db):
    """A client with an authenticated, non-admin session."""
    hashed_pw = security.security_service.get_password_hash("pw")
    db.add(models.User(username="turn-user", hashed_password=hashed_pw, is_admin=False))
    db.commit()
    response = client.post("/api/auth/login", json={"username": "turn-user", "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


@pytest.fixture
def fake_llm(monkeypatch, testing_session_local):
    """Replace the chat model with :class:`FakeLLM` for the test."""
    llm = FakeLLM()
    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    monkeypatch.setattr(llm_mod.LLMService, "__init__", lambda self, **_kw: None)

    async def fake_stream_agent_chat(self, system_prompt, tools, history, user_msg, message_formatter=None, **_kw):
        llm.seen.append({"user_msg": user_msg, "history": list(history)})
        if llm.mode == "hang":
            yield "Part one. "
            for _ in range(200):  # until stopped; never 10 s
                await asyncio.sleep(0.05)
            yield "never sent"
        elif llm.mode == "tools":
            by_name = {tool.name: tool for tool in tools}
            tracker = ToolEventTracker()
            while llm.tool_calls:
                name, args = llm.tool_calls.pop(0)
                async for event in by_name[name].astream_events(args, version="v2"):
                    handler = TOOL_EVENT_HANDLERS.get(event.get("event"))
                    if handler:
                        frame = getattr(tracker, handler)(event)
                        if frame is not None:
                            yield frame
            yield "Done."
        elif llm.mode == "steps":
            # First step: nothing added yet. Then the agent's next step reads its scratchpad.
            assert message_formatter([]) == []
            yield "Working. "
            for _ in range(200):
                added = [m for m in message_formatter([]) if isinstance(m, HumanMessage)]
                if added:
                    yield "Saw: " + added[-1].content.splitlines()[-1]
                    return
                await asyncio.sleep(0.05)
            yield "nothing added"
        elif llm.mode == "slow":
            yield "Answer. "
            await asyncio.sleep(0.5)  # writing its final answer: never reads the scratchpad again
        else:
            yield "Hi."

    async def fake_title(self, msg):
        return "Turn"

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", fake_stream_agent_chat)
    monkeypatch.setattr(llm_mod.LLMService, "generate_conversation_title", fake_title)
    return llm


def _receive_until(ws, predicate) -> list[str]:
    frames = []
    while True:
        frame = ws.receive_text()
        frames.append(frame)
        if predicate(frame) or frame.startswith("__ERROR__"):
            return frames


def _until_end(ws) -> list[str]:
    return _receive_until(ws, lambda frame: frame == "__END__")


def _conversation_id(frames: list[str]) -> int:
    return int(next(f for f in frames if f.startswith("__CONVERSATION_ID__:")).split(":")[1])


def _stored(db, conversation_id: int) -> list[tuple[str, str]]:
    db.expire_all()
    rows = (
        db.query(models.ConversationMessage)
        .filter(models.ConversationMessage.conversation_id == conversation_id)
        .order_by(models.ConversationMessage.created_at, models.ConversationMessage.id)
        .all()
    )
    return [(row.role.value, row.content) for row in rows]


def _stop(ws) -> None:
    ws.send_text(json.dumps({"type": "stop"}))


def _steer(ws, steer_id: str, text: str) -> None:
    ws.send_text(json.dumps({"type": "steer", "id": steer_id, "text": text}))


def _steered(frames: list[str]) -> list[dict]:
    prefix = chat_turn_control.STEERED_PREFIX
    return [json.loads(frame[len(prefix) :]) for frame in frames if frame.startswith(prefix)]


# -- stop ---------------------------------------------------------------------


def test_stop_ends_the_reply_keeps_what_was_said_and_the_connection(auth_client, fake_llm, db):
    """A stopped reply is stored with its closing note; the next message runs normally and sees it."""
    fake_llm.mode = "hang"
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("tell me a long story")
        frames = _receive_until(ws, lambda frame: frame == "Part one. ")
        started = time.monotonic()
        _stop(ws)
        frames += _until_end(ws)
        assert time.monotonic() - started < 5  # not the 10 s the fake would otherwise stream

        assert chat_turn_control.STOPPED_FRAME in frames
        assert chat_turn_control.STOPPED_NOTE in frames
        assert "never sent" not in frames
        conversation_id = _conversation_id(frames)
        assert _stored(db, conversation_id) == [
            ("user", "tell me a long story"),
            ("assistant", "Part one. " + chat_turn_control.STOPPED_NOTE),
        ]

        fake_llm.mode = "plain"
        ws.send_text("shorter please")
        frames = _until_end(ws)
    assert "Hi." in frames
    assert chat_turn_control.STOPPED_FRAME not in frames
    assert fake_llm.seen[-1]["history"] == [
        HistoryTurn("tell me a long story", "Part one. " + chat_turn_control.STOPPED_NOTE)
    ]


def test_stop_between_turns_changes_nothing(auth_client, fake_llm):
    """A stop frame with no reply running is consumed, never queued as a message."""
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        _stop(ws)
        ws.send_text("hello")
        frames = _until_end(ws)
    assert "Hi." in frames
    assert chat_turn_control.STOPPED_FRAME not in frames
    assert [seen["user_msg"] for seen in fake_llm.seen] == ["hello"]


def test_stop_refuses_a_call_waiting_for_approval(auth_client, fake_llm, db):
    """The waiting approval is refused as stopped: the tool never runs and the call is stored closed."""
    owner = db.query(models.User).filter_by(username="turn-user").one()
    entry = next(entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id == "planner.local.write")
    tool_policy.update_policy(db, owner.id, entry.id, chat_mode=tool_policy.CHAT_MODE_ASK, entry=entry)
    fake_llm.mode = "tools"
    fake_llm.tool_calls.append(("create_local_task", {"title": "Never"}))
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("add a task")
        _receive_until(ws, lambda frame: frame.startswith(TOOL_APPROVAL_PREFIX))
        _stop(ws)
        frames = _until_end(ws)

    events = [json.loads(f[len(TOOL_EVENT_PREFIX) :]) for f in frames if f.startswith(TOOL_EVENT_PREFIX)]
    assert (events[-1]["phase"], events[-1]["approval"]) == ("blocked", "stopped")
    assert events[-1]["result_preview"].startswith("BLOCKED: create_local_task was not run because the user stopped")
    assert chat_turn_control.STOPPED_FRAME in frames
    db.expire_all()
    assert db.query(models.PlannerTask).count() == 0
    rows = db.query(models.ConversationToolCall).all()
    assert [(row.tool_name, row.phase, row.approval) for row in rows] == [("create_local_task", "blocked", "stopped")]


def test_a_stopped_turn_refuses_tools_that_have_not_started():
    """Once stopped, a guarded tool answers BLOCKED instead of running; a new turn runs it again."""

    async def scenario():
        control = TurnControl()
        ran: list[str] = []
        log = ToolCallLog()
        tool = control.guard(
            StructuredTool.from_function(lambda: ran.append("x") or "ok", name="t", description="t"), "x.t", log
        )
        control.begin_turn()
        control.request_stop()
        assert tool.invoke({}) == "BLOCKED: t was not run because the user stopped this reply."
        assert ran == []
        assert [(r.tool_name, r.outcome, r.detail) for r in log.records] == [("t", "refused", "user_stopped")]
        control.end_turn()
        control.begin_turn()
        assert tool.invoke({}) == "ok"
        assert ran == ["x"]

    asyncio.run(scenario())


def test_a_stop_waits_for_the_running_tool_before_ending_the_stream():
    """A tool already running on a worker thread finishes first: nothing else uses the turn's session."""

    async def scenario():
        control = TurnControl()
        release = threading.Event()
        tool = control.guard(
            StructuredTool.from_function(lambda: release.wait(5) and "done", name="slow", description="s"),
            "x.slow",
            ToolCallLog(),
        )
        control.begin_turn()
        listener_calls: list[str] = []
        control.on_stop(lambda: listener_calls.append("stop"))

        async def stream():
            yield "a"
            await asyncio.to_thread(tool.invoke, {})
            yield "after tool"  # the stop came while the tool ran: never read
            await asyncio.sleep(10)

        tokens: list[str] = []

        async def consume():
            async for token in stoppable(stream(), control):
                tokens.append(token)

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.2)  # the tool is running now
        control.request_stop()
        await asyncio.sleep(0.4)
        assert not task.done()  # still waiting for the tool
        release.set()
        await asyncio.wait_for(task, 3)
        assert control.stopped
        assert listener_calls == ["stop"]
        assert tokens[0] == "a"

    asyncio.run(scenario())


def test_a_stop_wins_against_a_stream_that_answers_or_ends_first():
    """Text the model streams after a stop is dropped, and a stream that ends after one counts as stopped."""

    async def run(stream_factory):
        control = TurnControl()
        control.begin_turn()
        tokens = [token async for token in stoppable(stream_factory(control), control)]
        return tokens, control.stopped

    async def answers_after_stop(control):
        yield "a"
        control.request_stop()
        yield f"{TOOL_EVENT_PREFIX}{{}}"  # a protocol frame still goes through
        yield "Done."  # text after the stop: dropped
        yield "never read"

    async def ends_after_stop(control):
        yield "a"
        control.request_stop()

    assert asyncio.run(run(answers_after_stop)) == (["a", f"{TOOL_EVENT_PREFIX}{{}}"], True)
    assert asyncio.run(run(ends_after_stop)) == (["a"], True)


# -- steer ----------------------------------------------------------------------


def test_a_steer_reaches_the_running_turn_and_is_stored_before_the_reply(auth_client, fake_llm, db):
    """The agent reads the added message at its next step; reloading keeps both user messages, in order."""
    fake_llm.mode = "steps"
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("summarise my week")
        frames = _receive_until(ws, lambda frame: frame == "Working. ")
        _steer(ws, "s-1", "and include the weekend")
        frames += _until_end(ws)
    conversation_id = _conversation_id(frames)

    assert _steered(frames) == [{"id": "s-1", "mode": "inline", "text": "and include the weekend"}]
    assert "Saw: and include the weekend" in frames
    assert _stored(db, conversation_id) == [
        ("user", "summarise my week"),
        ("user", "and include the weekend"),
        ("assistant", "Working. Saw: and include the weekend"),
    ]

    # A reconnect rebuilds the history with both messages in the one turn.
    fake_llm.mode = "plain"
    with auth_client.websocket_connect(f"/ws/chat?tool_events=1&conversation_id={conversation_id}") as ws:
        ws.send_text("thanks")
        _until_end(ws)
    assert fake_llm.seen[-1]["history"] == [
        HistoryTurn("summarise my week\n\nand include the weekend", "Working. Saw: and include the weekend")
    ]


def test_a_steer_the_turn_never_read_runs_as_the_next_message(auth_client, fake_llm, db):
    """Sent while the model writes its final answer, the steer is announced as next and answered on its own."""
    fake_llm.mode = "slow"
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("quick question")
        frames = _receive_until(ws, lambda frame: frame == "Answer. ")
        _steer(ws, "s-2", "one more thing")
        frames += _until_end(ws)
        assert _steered(frames) == []
        fake_llm.mode = "plain"
        frames = _until_end(ws)

    assert _steered(frames) == [{"id": "s-2", "mode": "next", "text": "one more thing"}]
    assert frames.index(chat_turn_control.steer_marker("s-2", "next", "one more thing")) < frames.index("__START__")
    assert [seen["user_msg"] for seen in fake_llm.seen] == ["quick question", "one more thing"]
    assert _stored(db, _conversation_id_from_db(db))[-2:] == [("user", "one more thing"), ("assistant", "Hi.")]


def test_a_steer_after_a_stop_runs_next_instead_of_being_lost(auth_client, fake_llm):
    """Stopping a reply does not drop a message the user added to it."""
    fake_llm.mode = "hang"
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("go")
        _receive_until(ws, lambda frame: frame == "Part one. ")
        _stop(ws)
        _steer(ws, "s-3", "actually, do this instead")
        _until_end(ws)
        fake_llm.mode = "plain"
        frames = _until_end(ws)
    assert _steered(frames) == [{"id": "s-3", "mode": "next", "text": "actually, do this instead"}]
    assert fake_llm.seen[-1]["user_msg"] == "actually, do this instead"


def test_a_steer_between_turns_is_an_ordinary_message(auth_client, fake_llm):
    """A steer with no reply running is announced as next and answered as a message."""
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        _steer(ws, "s-4", "hello")
        frames = _until_end(ws)
    assert _steered(frames) == [{"id": "s-4", "mode": "next", "text": "hello"}]
    assert "Hi." in frames


def _conversation_id_from_db(db) -> int:
    db.expire_all()
    return db.query(models.Conversation).order_by(models.Conversation.id.desc()).first().id


def test_format_scratchpad_keeps_each_steer_after_the_steps_before_it():
    """A placed steer keeps its position as later steps are added after it."""

    async def scenario():
        control = TurnControl()
        control.begin_turn()

        def step(call_id: str):
            message = AIMessage(content="", tool_calls=[{"name": "t", "args": {}, "id": call_id}])
            action = ToolAgentAction(tool="t", tool_input={}, log="", message_log=[message], tool_call_id=call_id)
            return (action, f"result {call_id}")

        first = [step("c1")]
        assert control.handle_frame(json.dumps({"type": "steer", "id": "a", "text": "also B"}))
        messages = control.format_scratchpad(first)
        assert [type(m) for m in messages] == [AIMessage, ToolMessage, HumanMessage]
        assert messages[-1].content.endswith("also B")
        assert [s.id for s in control.drain_announcements()] == ["a"]
        assert control.drain_announcements() == []

        later = control.format_scratchpad([*first, step("c2")])
        assert [type(m) for m in later] == [AIMessage, ToolMessage, HumanMessage, AIMessage, ToolMessage]
        assert [s.text for s in control.placed_steers()] == ["also B"]
        assert control.end_turn() == []

    asyncio.run(scenario())


def test_steer_frames_outside_a_turn_or_without_text():
    """Only a turn consumes steers, at most MAX_PENDING_STEERS; empty ones are dropped."""

    async def scenario():
        control = TurnControl()
        steer = json.dumps({"type": "steer", "id": "x", "text": "hi"})
        assert control.handle_frame(steer) is False  # no turn: queued as a normal message
        control.begin_turn()
        assert control.handle_frame(json.dumps({"type": "steer", "id": "y", "text": "  "})) is True
        assert control.handle_frame("plain text") is False
        assert control.handle_frame(json.dumps({"type": "message", "text": "hi"})) is False
        for index in range(chat_turn_control.MAX_PENDING_STEERS):
            assert control.handle_frame(json.dumps({"type": "steer", "id": str(index), "text": "more"}))
        assert control.handle_frame(steer) is False  # full: queued as a normal message
        assert len(control.end_turn()) == chat_turn_control.MAX_PENDING_STEERS

    asyncio.run(scenario())


# -- voice ----------------------------------------------------------------------


def test_a_spoken_message_asks_for_a_speakable_reply_but_is_stored_as_said(auth_client, fake_llm, db):
    """Only the model's copy of a voice message carries the spoken-reply note."""
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text(json.dumps({"type": "message", "text": "what's on today", "input_mode": "voice"}))
        frames = _until_end(ws)
        ws.send_text(json.dumps({"type": "message", "text": "and tomorrow"}))
        _until_end(ws)

    spoken, typed = fake_llm.seen[0]["user_msg"], fake_llm.seen[1]["user_msg"]
    assert spoken.startswith("what's on today")
    assert "talking to you by voice" in spoken
    assert typed == "and tomorrow"
    assert _stored(db, _conversation_id(frames))[0] == ("user", "what's on today")
