"""A chat reply that runs out of steps says so and offers to go on (``chat_max_steps``)."""

import asyncio
import json

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from janus import config, models, security
from janus import database as db_module
from janus import llm_service as llm_mod
from janus.services.agent_events import StepLimit
from janus.services.ui_blocks import UI_BLOCK_PREFIX
from janus.websocket import chat_turn_control

# db, client and testing_session_local fixtures are provided by conftest.py


class _ToolCallingFake(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


@tool
def look(q: str) -> str:
    """Look something up."""
    return "nothing yet"


def _asks_for_a_tool(number: int) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": "look", "args": {"q": str(number)}, "id": f"c{number}"}])


def _reply(responses: list[AIMessage], limit: StepLimit) -> str:
    service = object.__new__(llm_mod.LLMService)
    service.llm = _ToolCallingFake(responses=responses)

    async def collect():
        return [token async for token in service.stream_agent_chat("sys", [look], [], "go", step_limit=limit)]

    return "".join(token for token in asyncio.run(collect()) if not token.startswith("__"))


def test_the_agent_stops_at_the_limit_and_says_so_to_its_caller():
    """A model that keeps calling tools is stopped after the allowed rounds, and the limit knows it."""
    limit = StepLimit(3)

    text = _reply([_asks_for_a_tool(number) for number in range(10)], limit)

    assert (limit.rounds, limit.reached) == (3, True)
    assert "Agent stopped" not in text  # the executor's placeholder never reaches the user


def test_a_reply_that_ends_within_the_limit_is_not_paused():
    """Using the last allowed round for the answer is not running out."""
    limit = StepLimit(3)

    _reply([_asks_for_a_tool(1), _asks_for_a_tool(2), AIMessage(content="All done.")], limit)

    assert (limit.rounds, limit.reached) == (3, False)


def test_a_model_quoting_the_placeholder_is_not_taken_for_the_limit():
    """Only the executor's own answer after the last round counts, not the same words from the model."""
    limit = StepLimit(3)

    _reply([AIMessage(content="Agent stopped due to max iterations.")], limit)

    assert not limit.reached


@pytest.fixture
def auth_client(client, db):
    """A signed-in client."""
    db.add(models.User(username="limit-user", hashed_password=security.security_service.get_password_hash("pw")))
    db.commit()
    assert client.post("/api/auth/login", json={"username": "limit-user", "password": "pw"}).status_code == 200
    return client


@pytest.fixture
def out_of_steps(monkeypatch, testing_session_local):
    """A model stream that used up its steps on the first message and answers the second."""
    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    monkeypatch.setattr(llm_mod.LLMService, "__init__", lambda self, **_kw: None)
    monkeypatch.setattr(config.settings, "chat_max_steps", 7)
    heard: list[str] = []

    async def stream(self, system_prompt, tools, history, user_msg, *, step_limit, **_kwargs):
        heard.append(user_msg)
        if len(heard) == 1:
            step_limit.reached = True
            yield "Half the list is checked."
        else:
            yield "The rest is checked too."

    async def title(self, msg):
        return "Long work"

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", stream)
    monkeypatch.setattr(llm_mod.LLMService, "generate_conversation_title", title)
    return heard


def _until_end(ws) -> list[str]:
    frames = []
    while not frames or frames[-1] != "__END__":
        frames.append(ws.receive_text())
        assert not frames[-1].startswith("__ERROR__"), frames[-1]
    return frames


def test_a_reply_at_its_limit_ends_with_a_note_and_a_continue_button(auth_client, out_of_steps, db):
    """The user reads that Janus paused and after how many steps, and gets the button; pressing it goes on."""
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("check the whole list")
        frames = _until_end(ws)
        assert "\n\n_I paused after 7 steps._" in frames
        blocks = [json.loads(f[len(UI_BLOCK_PREFIX) :]) for f in frames if f.startswith(UI_BLOCK_PREFIX)]
        assert [(b["type"], b["title"], b["options"]) for b in blocks] == [("replies", "Shall I go on?", ["Continue"])]

        stored = db.query(models.ConversationMessage).filter_by(role=models.MessageRole.ASSISTANT).one()
        assert stored.content == "Half the list is checked.\n\n_I paused after 7 steps._"
        assert [block.block_type for block in stored.ui_blocks] == ["replies"]

        ws.send_text(f"{chat_turn_control.PAUSED_QUESTION} {chat_turn_control.PAUSED_ANSWER}")
        assert "The rest is checked too." in _until_end(ws)
    assert "Continue" in out_of_steps[1]


def test_a_client_without_buttons_is_told_how_to_go_on(auth_client, out_of_steps):
    """Without UI blocks the note itself says what to write."""
    with auth_client.websocket_connect("/ws/chat") as ws:
        ws.send_text("check the whole list")
        frames = _until_end(ws)
    assert '\n\n_I paused after 7 steps. Write "Continue" and I go on._' in frames
    assert not any(frame.startswith(UI_BLOCK_PREFIX) for frame in frames)
