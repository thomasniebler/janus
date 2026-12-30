"""The sample reply on the Character page: the draft's voice, no private data, clear failures."""

from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from janus import models, security
from janus.services import character_sample

CHARACTER = {
    "name": "Pip",
    "identity": "A cheeky owl.",
    "core_values": ["Be useful"],
    "non_negotiables": ["Do not invent facts"],
    "traits": [],
    "additional_instructions": "Rhyme when you can.",
}


@pytest.fixture
def auth_client(client, db):
    """Return a client logged in as a test user."""
    db.add(models.User(username="admin", hashed_password=security.security_service.get_password_hash("admin")))
    db.commit()
    response = client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


def _model(monkeypatch, answer):
    """Let the chat model give ``answer`` (or raise it); returns the messages of each call."""
    calls = []

    def invoke(messages):
        calls.append(messages)
        if isinstance(answer, Exception):
            raise answer
        return AIMessage(content=answer)

    def build(_db, _choice, *, purpose):
        assert purpose == "chat"
        return SimpleNamespace(llm=SimpleNamespace(invoke=invoke))

    monkeypatch.setattr(character_sample.llm_service, "build_llm_service", build)
    return calls


def test_the_sample_uses_the_unsaved_character_and_no_private_data(auth_client, db, monkeypatch):
    """The prompt is the chat's with the draft's voice last; memory stays out and nothing is saved."""
    user = db.query(models.User).filter_by(username="admin").one()
    db.add(models.AgentMemoryFact(user_id=user.id, summary="Allergic to nuts", pin=models.AgentMemoryPin.PINNED.value))
    db.commit()
    calls = _model(monkeypatch, " Hoo's up early? ")

    response = auth_client.post("/api/character/sample", json={"character": CHARACTER, "message": "Morning!"})

    assert response.status_code == 200
    assert response.json() == {"reply": "Hoo's up early?", "error": None}
    system, human = calls[0]
    assert human.content == "Morning!"
    assert "Rhyme when you can." in system.content.split("# How you talk\n")[1]
    assert "# This is a sample" in system.content
    assert "Allergic to nuts" not in system.content
    assert db.query(models.CharacterProfile).count() == 0


def test_a_failing_model_is_explained(auth_client, monkeypatch):
    """The page gets a safe message instead of a server error."""
    _model(monkeypatch, RuntimeError("connection refused at http://10.0.0.1"))
    body = auth_client.post("/api/character/sample", json={"character": CHARACTER, "message": "Hi"}).json()
    assert body["reply"] is None
    assert body["error"].startswith("Janus cannot reach the configured LLM provider")


def test_an_empty_answer_is_an_error(auth_client, monkeypatch):
    """Silence is not shown as a reply."""
    _model(monkeypatch, "  ")
    body = auth_client.post("/api/character/sample", json={"character": CHARACTER, "message": "Hi"}).json()
    assert body == {"reply": None, "error": "The model answered with nothing. Please try again."}


def test_the_sample_needs_a_login(client, monkeypatch):
    """Nobody else can spend the owner's tokens."""
    calls = _model(monkeypatch, "Hi")
    response = client.post("/api/character/sample", json={"character": CHARACTER, "message": "Hi"})
    assert response.status_code in (401, 403)
    assert calls == []
