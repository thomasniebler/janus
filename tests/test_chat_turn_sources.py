"""The chat tells a client which memory facts the reply looked up (#241)."""

import json

import pytest
from test_chat_tool_approval import _until_end
from test_chat_tool_approval import auth_client as auth_client  # noqa: PLC0414  (fixture)
from test_chat_tool_approval import script as script  # noqa: PLC0414  (fixture)

from janus import models

PREFIX = "__TURN_SOURCES__:"


@pytest.fixture
def fact(db, auth_client):
    """One fact of the signed-in user, learned in a chat."""
    owner = db.query(models.User).filter(models.User.username == "approval-user").one()
    chat = models.Conversation(user_id=owner.id, title="Work")
    db.add(chat)
    db.flush()
    row = models.AgentMemoryFact(
        user_id=owner.id,
        summary="Works at the harbour",
        source=models.AgentMemorySource.AGENT,
        source_conversation_id=chat.id,
    )
    db.add(row)
    db.commit()
    return row


def test_a_reply_that_read_memory_names_the_facts_before_it_ends(auth_client, script, fact):
    """The frame comes once, after the reply is stored and before the turn ends."""
    script.append(("list_memory_facts", {}))
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("where do I work?")
        frames = _until_end(ws)

    (sources,) = [json.loads(frame[len(PREFIX) :]) for frame in frames if frame.startswith(PREFIX)]
    assert sources == [
        {"kind": "fact", "id": fact.id, "text": "Works at the harbour", "conversation_id": fact.source_conversation_id}
    ]
    assert frames[-2].startswith(PREFIX)


def test_a_reply_that_looked_nothing_up_sends_no_sources(auth_client, script, fact):
    """Nothing to tell is no frame."""
    with auth_client.websocket_connect("/ws/chat?tool_events=1") as ws:
        ws.send_text("hello")
        frames = _until_end(ws)

    assert not any(frame.startswith(PREFIX) for frame in frames)


def test_a_client_that_shows_no_tool_events_gets_no_sources(auth_client, script, fact):
    """An older client would print a frame it does not know as part of the reply."""
    script.append(("list_memory_facts", {}))
    with auth_client.websocket_connect("/ws/chat") as ws:
        ws.send_text("where do I work?")
        frames = _until_end(ws)

    assert not any(frame.startswith(PREFIX) for frame in frames)
