"""Every chat is its own session: independent of other chats, and of the browser that watches it."""

import asyncio
import json
import threading
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy import event as sa_event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

import janus.database as db_module
import janus.llm_service as llm_mod
from janus import models, security
from janus.services import live_chats
from janus.services.conversation_service import ConversationService
from janus.websocket.chat_frames import RESUME_PREFIX, USER_MESSAGE_PREFIX

# The app's threads and the test each need a connection of their own.
pytestmark = pytest.mark.usefixtures("file_database")

WAIT = 10


class _Model:
    """A chat model that writes "Working", then holds the reply until the test releases that message."""

    def __init__(self):
        self.started: dict[str, threading.Event] = {}
        self.released: dict[str, threading.Event] = {}
        self.fail: set[str] = set()

    def hold(self, message: str) -> None:
        self.started[message] = threading.Event()
        self.released[message] = threading.Event()


@pytest.fixture
def auth_client(client, db):
    """A client with an authenticated, non-admin session."""
    hashed_pw = security.security_service.get_password_hash("pw")
    db.add(models.User(username="chat-user", hashed_password=hashed_pw, is_admin=False))
    db.commit()
    response = client.post("/api/auth/login", json={"username": "chat-user", "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


@pytest.fixture
def model(monkeypatch, testing_session_local):
    """The scripted chat model; an unknown message is answered at once."""
    script = _Model()
    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    monkeypatch.setattr(llm_mod.LLMService, "__init__", lambda self, **_kw: None)

    async def stream(self, system_prompt, tools, history, user_msg, **_kwargs):
        yield "Working"
        if user_msg in script.released:
            script.started[user_msg].set()
            deadline = time.monotonic() + WAIT
            while not script.released[user_msg].is_set() and time.monotonic() < deadline:
                await asyncio.sleep(0.01)
        if user_msg in script.fail:
            raise RuntimeError("model gone")
        yield f" done: {user_msg}"

    async def title(self, msg):
        return "Title"

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", stream)
    monkeypatch.setattr(llm_mod.LLMService, "generate_conversation_title", title)
    yield script
    for event in script.released.values():
        event.set()


def _new_chat(client) -> int:
    return client.post("/api/conversations/", json={}).json()["id"]


def _open(client, chat: int):
    return client.websocket_connect(f"/ws/chat?tool_events=1&resume=1&conversation_id={chat}")


def _until(ws, last: str) -> list[str]:
    frames = []
    while not frames or not frames[-1].startswith((last, "__ERROR__")):
        frames.append(ws.receive_text(timeout=WAIT))
    return frames


def _resume(ws) -> dict:
    return json.loads(_until(ws, RESUME_PREFIX)[-1][len(RESUME_PREFIX) :])


def _summary(client, chat: int) -> dict:
    return next(item for item in client.get("/api/conversations/").json() if item["id"] == chat)


def _wait_until(check) -> None:
    deadline = time.monotonic() + WAIT
    while not check():
        assert time.monotonic() < deadline, "condition not reached"
        time.sleep(0.02)


def test_a_second_chat_answers_while_the_first_still_works(auth_client, model):
    """Two chats run side by side; neither waits for the other."""
    model.hold("slow")
    slow, quick = _new_chat(auth_client), _new_chat(auth_client)
    with _open(auth_client, slow) as first, _open(auth_client, quick) as second:
        first.send_text("slow")
        assert model.started["slow"].wait(WAIT)
        second.send_text("quick")
        assert " done: quick" in _until(second, "__END__")
        assert _summary(auth_client, slow)["activity"] == "running"
        model.released["slow"].set()
        assert " done: slow" in _until(first, "__END__")


def test_a_reply_nobody_watches_finishes_and_is_marked_new(auth_client, model, db):
    """Leaving a chat stops nothing; the finished reply marks the chat as new until it is opened."""
    model.hold("later")
    chat = _new_chat(auth_client)
    ws = _open(auth_client, chat)
    ws.send_text("later")
    assert model.started["later"].wait(WAIT)
    ws._connection.close()
    model.released["later"].set()
    ws.close()  # waits for the session to end

    assert _summary(auth_client, chat) | {"activity": None, "unread": True} == _summary(auth_client, chat)
    detail = auth_client.get(f"/api/conversations/{chat}").json()
    assert [message["content"] for message in detail["messages"]] == ["later", "Working done: later"]
    opened = _summary(auth_client, chat)
    assert opened["unread"] is False
    assert db.query(models.AgentMemoryFact).count() == 0


def test_coming_back_mid_reply_shows_it_from_the_start(auth_client, model, db):
    """The client learns which message is being answered, gets the frames so far, then the live ones."""
    model.hold("long")
    user_id = db.query(models.User.id).filter_by(username="chat-user").scalar()
    chat = _new_chat(auth_client)
    ws = _open(auth_client, chat)
    assert _resume(ws) == {
        "running": False,
        "user_message_id": None,
        "last_message_id": None,
        "queued": [],
        "error": None,
    }
    ws.send_text("long")
    assert model.started["long"].wait(WAIT)
    # Sent on leaving: they wait on the server and run without a browser.
    ws.send_json({"type": "message", "id": "q-1", "text": "and then"})
    _wait_until(lambda: live_chats.get(user_id, chat)._queue)
    ws._connection.close()

    with _open(auth_client, chat) as again:
        state = _resume(again)
        stored = auth_client.get(f"/api/conversations/{chat}").json()["messages"]
        assert state["running"] is True
        assert [(m["id"], m["content"]) for m in stored] == [(state["user_message_id"], "long")]
        assert state["queued"] == [{"id": "q-1", "text": "and then"}]
        replayed = _until(again, "Working")
        assert replayed[-2:] == ["__START__", "Working"]
        model.released["long"].set()
        assert " done: long" in _until(again, "__END__")
        follow_up = _until(again, "__END__")
        shown = next(frame for frame in follow_up if frame.startswith(USER_MESSAGE_PREFIX))
        assert json.loads(shown[len(USER_MESSAGE_PREFIX) :]) == {"id": "q-1", "text": "and then"}
        assert " done: and then" in follow_up
    ws.close()


def test_two_tabs_on_one_chat_see_the_same_turn(auth_client, model):
    """The second tab shows the message the first one sent, and its reply."""
    chat = _new_chat(auth_client)
    with _open(auth_client, chat) as one, _open(auth_client, chat) as two:
        _resume(one), _resume(two)
        one.send_text("hello")
        first, second = _until(one, "__END__"), _until(two, "__END__")
    assert not any(frame.startswith(USER_MESSAGE_PREFIX) for frame in first)
    assert any(frame.startswith(USER_MESSAGE_PREFIX) for frame in second)
    assert " done: hello" in first and " done: hello" in second


def test_a_failure_nobody_saw_is_told_on_return(auth_client, model):
    """An unwatched reply that fails is not silent: the next visit says so, once."""
    model.hold("breaks")
    model.fail.add("breaks")
    chat = _new_chat(auth_client)
    ws = _open(auth_client, chat)
    ws.send_text("breaks")
    assert model.started["breaks"].wait(WAIT)
    ws._connection.close()
    model.released["breaks"].set()
    ws.close()

    assert _summary(auth_client, chat)["unread"] is True
    with _open(auth_client, chat) as again:
        assert _resume(again)["error"]
    with _open(auth_client, chat) as again:
        assert _resume(again)["error"] is None


def test_deleting_a_chat_stops_its_unwatched_reply(auth_client, model, db):
    """A deleted chat does not go on working in the background."""
    model.hold("gone")
    chat = _new_chat(auth_client)
    ws = _open(auth_client, chat)
    ws.send_text("gone")
    assert model.started["gone"].wait(WAIT)
    ws._connection.close()
    assert auth_client.delete(f"/api/conversations/{chat}").status_code == 204
    ws.close()  # returns without releasing the model
    db.expire_all()
    assert db.query(models.ConversationMessage).count() == 0


def test_a_reply_stored_during_the_delete_does_not_outlive_its_chat(db, file_database):
    """The delete holds the write lock before it reads the messages, so no reply slips in after that."""
    user = models.User(username="u", hashed_password="x")
    db.add(user)
    db.commit()
    chat = models.Conversation(user_id=user.id, title="t")
    db.add(chat)
    db.commit()
    impatient = create_engine(file_database.url, connect_args={"timeout": 0.1})
    outcome = []

    @sa_event.listens_for(db, "before_flush")
    def store_a_reply(*_args):
        with sessionmaker(bind=impatient)() as turn:
            turn.add(models.ConversationMessage(conversation_id=chat_id, role="assistant", content="late"))
            try:
                turn.commit()
            except OperationalError as error:
                outcome.append(str(error.orig))

    chat_id = chat.id
    assert ConversationService(db).delete_conversation_for_user(chat_id, user.id)
    impatient.dispose()
    assert outcome == ["database is locked"]
    assert db.query(models.ConversationMessage).count() == 0
