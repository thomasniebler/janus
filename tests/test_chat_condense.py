"""The main chat's older turns become a summary, and nothing gets lost when that fails.

The lines of finished work the same pass writes are covered in ``test_chat_episodes.py``.
"""

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from janus import models, toolset_selection
from janus.services import chat_condense


@pytest.fixture
def chat(db):
    """A main chat with 40 turns."""
    user = models.User(username="long", hashed_password="x")
    db.add(user)
    db.flush()
    conversation = models.Conversation(user_id=user.id, is_main=True, title="Main chat")
    db.add(conversation)
    db.flush()
    _talk(db, conversation, 0, 40)
    return conversation


def _talk(db, conversation, first, last):
    for number in range(first, last):
        for role, text in ((models.MessageRole.USER, "q"), (models.MessageRole.ASSISTANT, "a")):
            db.add(models.ConversationMessage(conversation_id=conversation.id, role=role, content=f"{text}{number}"))
            db.flush()
    db.commit()


@pytest.fixture
def utility(monkeypatch):
    """The utility model; records its prompts."""
    prompts = []

    async def ainvoke(prompt):
        prompts.append(prompt)
        return AIMessage(content=json.dumps({"summary": f"notes {len(prompts)}", "finished": []}))

    service = SimpleNamespace(llm=SimpleNamespace(ainvoke=ainvoke))
    monkeypatch.setattr(toolset_selection, "utility_service", lambda db, timeout: service)
    return prompts


def test_old_turns_become_one_summary_in_front(db, chat, utility):
    """The newest turns stay word for word; the next pass builds on the summary."""
    updated = chat.updated_at
    assert asyncio.run(chat_condense.condense(db, chat.id))
    _messages, history = chat_condense.load(db, chat)
    assert (history[0].user, history[0].assistant) == (chat_condense.SUMMARY_PLACEHOLDER, "notes 1")
    assert [turn.user for turn in history[1:]] == [f"q{number}" for number in range(20, 40)]
    assert chat.updated_at == updated
    assert "q0" in utility[0][1].content and "q20" not in utility[0][1].content

    assert not asyncio.run(chat_condense.condense(db, chat.id))  # short again
    _talk(db, chat, 40, 60)
    assert asyncio.run(chat_condense.condense(db, chat.id))
    assert "notes 1" in utility[1][1].content and "q19" not in utility[1][1].content
    assert db.query(models.ConversationMessage).count() == 120  # nothing is deleted


def test_other_chats_are_never_condensed(db, chat, utility):
    """Only the main chat grows without end."""
    chat.is_main = False
    db.commit()
    assert not asyncio.run(chat_condense.condense(db, chat.id))
    assert not asyncio.run(chat_condense.condense(db, 999))


def test_a_steer_stays_with_its_turn(db, chat):
    """A message added to a running reply is not split from it."""
    rows = [SimpleNamespace(role=models.MessageRole(role)) for role in ("user", "user", "assistant", "user")]
    assert chat_condense._turn_starts(rows) == [0, 3]


@pytest.mark.parametrize("answer", [RuntimeError("no model"), ""])
def test_a_failure_keeps_the_whole_history(db, chat, utility, monkeypatch, testing_session_local, answer):
    """Without a usable utility model the chat goes on as before."""

    async def ainvoke(prompt):
        if isinstance(answer, Exception):
            raise answer
        return AIMessage(content=answer)

    monkeypatch.setattr(chat_condense.database, "SessionLocal", testing_session_local)
    monkeypatch.setattr(
        toolset_selection, "utility_service", lambda db, timeout: SimpleNamespace(llm=SimpleNamespace(ainvoke=ainvoke))
    )

    chat_condense.start(chat)
    for worker in list(chat_condense._workers.values()):
        worker.join(10)
    db.expire_all()
    assert chat.summary is None and len(chat_condense.load(db, chat)[1]) == 40
    assert not chat_condense._workers


def test_one_worker_per_chat(chat, monkeypatch):
    """A second reply while the first condensing still runs starts no second one."""
    release, runs = threading.Event(), []

    async def condense(db, conversation_id):
        runs.append(conversation_id)
        release.wait(10)

    monkeypatch.setattr(chat_condense, "condense", condense)
    chat_condense.start(chat)
    worker = chat_condense._workers[chat.id]
    chat_condense.start(chat)
    release.set()
    worker.join(10)
    assert runs == [chat.id] and not chat_condense._workers
