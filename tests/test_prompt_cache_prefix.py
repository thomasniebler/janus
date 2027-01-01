"""The fixed part of the chat prompt stays the same from message to message, so a provider can cache it."""

import pytest

from janus import database as db_module
from janus import llm_service as llm_mod
from janus import models, security

# db, client and testing_session_local fixtures are provided by conftest.py


@pytest.fixture
def auth_client(client, db):
    """A signed-in client."""
    db.add(models.User(username="cache-user", hashed_password=security.security_service.get_password_hash("pw")))
    db.commit()
    assert client.post("/api/auth/login", json={"username": "cache-user", "password": "pw"}).status_code == 200
    return client


@pytest.fixture
def prompts(monkeypatch, testing_session_local):
    """What each model call of a chat is given: the system prompt, the tool names and the message."""
    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    monkeypatch.setattr(llm_mod.LLMService, "__init__", lambda self, **_kw: None)
    seen: list[tuple[str, list[str], str]] = []

    async def stream(self, system_prompt, tools, history, user_msg, **_kwargs):
        seen.append((system_prompt, [tool.name for tool in tools], user_msg))
        yield "Fine."

    async def title(self, msg):
        return "Cache"

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", stream)
    monkeypatch.setattr(llm_mod.LLMService, "generate_conversation_title", title)
    return seen


def _say(ws, text: str) -> None:
    ws.send_text(text)
    while ws.receive_text() != "__END__":
        pass


def test_the_system_prompt_and_the_tools_are_identical_between_two_messages(auth_client, prompts):
    """Nothing that changes per message (time, page, what was skipped) is in the cached part; it rides the message."""
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        _say(ws, "What is on today?")
        _say(ws, "And tomorrow?")

    (first_prompt, first_tools, first_message), (second_prompt, second_tools, second_message) = prompts
    assert first_prompt == second_prompt
    assert first_tools == second_tools
    assert first_message != second_message
