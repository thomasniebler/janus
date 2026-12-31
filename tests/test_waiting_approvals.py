"""Approval requests that outlive their reply: they wait, run once when approved, and the thread goes on."""

import threading

import pytest
from thread_fixtures import START, main_chat, open_chat, say, start, states, threads, until, wait_until
from thread_fixtures import model as model
from thread_fixtures import user as user

from janus import config, models, parked_approvals, security, tool_policy
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.services import chat_approvals, live_chats, thread_todos
from janus.services.chat_threads import ChatThreadError
from janus.services.tool_approval import TOOL_APPROVAL_PREFIX

pytestmark = pytest.mark.usefixtures("file_database")

ENTRY = next(entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id == "planner.local.write")
GO_ON = "(Go on now that the user answered your approval request.)"
MILK = ("create_local_task", {"title": "Buy milk", "description": "", "due_at": None})


def _switch(db, user, mode) -> None:
    tool_policy.update_policy(db, user.id, ENTRY.id, chat_mode=mode, entry=ENTRY)


@pytest.fixture
def ask(file_database, db, user):
    """Planner changes ask before every call."""
    _switch(db, user, tool_policy.CHAT_MODE_ASK)


@pytest.fixture
def impatient(monkeypatch):
    """Replies hardly wait for an answer."""
    monkeypatch.setattr(config.settings, "chat_tool_approval_timeout_seconds", 0.1)


def _thread(client, model, *calls) -> int:
    """A thread whose task makes ``calls``; returns once its reply is over."""
    model.calls["go"] = [start("Task", "Add a task")]
    model.calls[START] = list(calls or [MILK])
    say(client, main_chat(client), "go")
    wait_until(lambda: any(START in turn["message"] for turn in model.turns))
    (thread,) = threads(client)
    wait_until(lambda: len(client.get(f"/api/conversations/{thread['id']}").json()["messages"]) == 1)
    return thread["id"]


def _waiting(client) -> list[dict]:
    return [item for item in client.get("/api/waiting").json()["items"] if item["kind"] == "approval"]


def _decide(client, approval_id: int, decision: str) -> int:
    return client.post(f"/api/waiting/approvals/{approval_id}", json={"decision": decision}).status_code


def _tasks(db) -> list[str]:
    db.expire_all()
    return [task.title for task in db.query(models.PlannerTask).all()]


def _messages(client, thread: int) -> list[dict]:
    return client.get(f"/api/conversations/{thread}").json()["messages"]


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_a_late_approval_runs_the_call_once_and_the_thread_goes_on(client, model, db):
    """The reply has long ended; Approve runs exactly that call, and Janus hears of the result."""
    thread = _thread(client, model)
    assert states(client) == ["approval"]
    (item,) = _waiting(client)
    assert item["is_blocking"] and item["thread"]["id"] == thread
    assert item["approval"]["args"]["title"] == "Buy milk"
    assert list(item["approval"]["args"])[0] == "title"  # in the tool's order, which is how the user reads it
    assert _tasks(db) == []

    assert _decide(client, item["id"], "approve") == 204
    wait_until(lambda: len(_messages(client, thread)) == 2)

    assert _tasks(db) == ["Buy milk"]
    assert _waiting(client) == []
    assert _decide(client, item["id"], "approve") == 404  # an answer counts once
    assert states(client) == ["open"]
    turn = model.turns[-1]
    assert turn["message"].endswith(GO_ON)
    assert "Outcome: approved" in turn["message"] and "Buy milk" in turn["message"]
    # The stored call now says what became of it, for the user and for later turns.
    (call,) = _messages(client, thread)[0]["tool_calls"]
    assert (call["approval"], call["phase"]) == ("approved", "end")
    assert db.query(models.ChatApproval).count() == 0

    # Told once, and the reply it wrote by itself is part of what the model remembers.
    say(client, thread, "and now?")
    assert "Outcome:" not in model.turns[-1]["message"]
    assert GO_ON in model.turns[-1]["history"][-1].assistant
    assert _tasks(db) == ["Buy milk"]


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_a_late_no_runs_nothing_and_the_thread_hears_of_it(client, model, db):
    """Deny after the reply: nothing runs, Janus goes on without it."""
    thread = _thread(client, model)
    (item,) = _waiting(client)
    assert _decide(client, item["id"], "deny") == 204
    wait_until(lambda: len(_messages(client, thread)) == 2)
    assert _tasks(db) == []
    assert "the user declined it" in model.turns[-1]["message"]
    (call,) = _messages(client, thread)[0]["tool_calls"]
    assert (call["approval"], call["phase"]) == ("denied", "blocked")


@pytest.mark.usefixtures("file_database", "ask")
def test_the_list_answers_a_reply_that_still_waits(client, model, db):
    """While the reply waits, the answer goes to it: no second turn, and the call runs once."""
    model.calls["go"] = [start("Task", "Add a task")]
    model.calls[START] = [MILK]
    say(client, main_chat(client), "go")
    wait_until(lambda: states(client) == ["approval"])
    (item,) = _waiting(client)
    assert _decide(client, item["id"], "approve") == 204
    wait_until(lambda: states(client) == ["open"])
    assert _tasks(db) == ["Buy milk"]
    assert not any(GO_ON in turn["message"] for turn in model.turns)
    assert db.query(models.ChatApproval).count() == 0


@pytest.mark.usefixtures("file_database", "ask")
def test_an_ended_session_leaves_the_request_open(client, model, db):
    """What a shutdown does to a waiting reply: it ends, and the request stays."""
    main = main_chat(client)
    model.calls["add"] = [MILK]
    with open_chat(client, main) as ws:
        ws.send_text("add")
        until(ws, TOOL_APPROVAL_PREFIX)
        session = live_chats.get(db.query(models.User).one().id, main)
        client.server_loop().call_soon_threadsafe(session._refuse_waiting)
        until(ws, "__END__")
    (item,) = _waiting(client)
    assert item["thread"]["is_main"]
    assert _decide(client, item["id"], "approve") == 204
    wait_until(lambda: _tasks(db) == ["Buy milk"])


@pytest.mark.usefixtures("file_database", "ask")
def test_stopping_the_reply_withdraws_the_request(client, model, db):
    """Stop means no: nothing is left to answer."""
    main = main_chat(client)
    model.calls["add"] = [MILK]
    with open_chat(client, main) as ws:
        ws.send_text("add")
        until(ws, TOOL_APPROVAL_PREFIX)
        ws.send_text('{"type": "stop"}')
        until(ws, "__END__")
    assert db.query(models.ChatApproval).count() == 0
    assert _tasks(db) == []


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_the_same_call_does_not_ask_twice(client, model, db):
    """A model that repeats a waiting call gets the same answer, not a second request."""
    _thread(client, model, MILK, MILK, ("create_local_task", {**MILK[1], "title": "Buy bread"}))
    assert [item["approval"]["args"]["title"] for item in _waiting(client)] == ["Buy bread", "Buy milk"]


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_what_changed_since_applies(client, model, db, user):
    """A tool switched Off after the request does not run, whatever the user presses."""
    thread = _thread(client, model)
    _switch(db, user, tool_policy.CHAT_MODE_OFF)
    (item,) = _waiting(client)
    assert _decide(client, item["id"], "approve") == 204
    wait_until(lambda: len(_messages(client, thread)) == 2)
    assert _tasks(db) == []
    assert "switched it off" in model.turns[-1]["message"]


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_always_allow_also_counts_for_the_next_call(client, model, db, user):
    """Always allow runs the call and switches the tool."""
    _thread(client, model)
    (item,) = _waiting(client)
    assert _decide(client, item["id"], "always") == 204
    wait_until(lambda: _tasks(db) == ["Buy milk"])
    assert ENTRY.id in tool_policy.chat_preconfirmed_tool_ids(db, user.id, [ENTRY])


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_only_the_owner_answers(client, model, db):
    """Another user's request does not exist, and is not listed."""
    _thread(client, model)
    (item,) = _waiting(client)
    db.add(models.User(username="other", hashed_password=security.security_service.get_password_hash("pw")))
    db.commit()
    response = client.post("/api/auth/login", json={"username": "other", "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    assert _waiting(client) == []
    assert _decide(client, item["id"], "approve") == 404
    assert _tasks(db) == []


@pytest.mark.usefixtures("file_database", "ask", "impatient")
def test_a_closed_or_deleted_thread_asks_nothing(client, model, db, user):
    """Janus cannot finish a thread that waits; the user can, and that withdraws the request, like deleting it."""
    thread = _thread(client, model)
    row = db.get(models.Conversation, thread)
    with pytest.raises(ChatThreadError, match="approval"):
        row.work_steps = None
        thread_todos.check_can_finish(db, row, todo_done=False)
    db.rollback()
    assert client.patch(f"/api/conversations/{thread}", json={"done": True}).status_code == 200
    assert _waiting(client) == []

    asked = chat_approvals.ask(user.id, thread, _card("again"), {"title": "x"})
    assert asked is not None
    assert client.delete(f"/api/conversations/{thread}").status_code == 204
    db.expire_all()
    assert db.query(models.ChatApproval).count() == 0


def _card(call_id: str) -> dict[str, str]:
    return {
        "call_id": call_id,
        "tool_id": ENTRY.id,
        "tool_name": "create_local_task",
        "display_name": ENTRY.display_name,
        "risk_level": "medium",
        "reason": "Create tasks.",
    }


def test_a_restart_during_the_call_is_told_and_not_repeated(client, model, db, user):
    """Nobody knows whether an interrupted call finished: it does not run again, and Janus says so."""
    main = main_chat(client)
    say(client, main, "hello")
    asked = chat_approvals.ask(user.id, main, _card("call"), MILK[1])
    assert chat_approvals.start(db, asked.id, chat_approvals.RUNNING)
    parked_approvals.recover()
    wait_until(lambda: model.turns[-1]["message"].endswith(GO_ON))
    assert "nobody knows whether it finished" in model.turns[-1]["message"]
    wait_until(lambda: db.query(models.ChatApproval).count() == 0)
    assert _tasks(db) == []


def test_an_answer_during_a_reply_is_heard_after_it(client, model, db, user):
    """The thread is at work on something else when the user answers: it hears of the outcome right after."""
    main = main_chat(client)
    model.hold = threading.Event()
    model.calls["go"] = [start("Task", "Something long")]
    say(client, main, "go")
    (thread,) = threads(client)
    asked = chat_approvals.ask(user.id, thread["id"], _card("call"), MILK[1])
    assert _decide(client, asked.id, "deny") == 204
    model.hold.set()
    wait_until(lambda: model.turns[-1]["message"].endswith(GO_ON))


def test_arguments_that_cannot_be_kept_ask_only_while_the_reply_waits(user):
    """Nothing is stored for a call that could not be repeated exactly."""
    assert chat_approvals.ask(user.id, 1, _card("call"), {"handle": object()}) is None


@pytest.mark.parametrize("found", [True, False])
def test_a_button_in_telegram_answers_a_late_request(client, model, db, user, found):
    """By its call; one that no longer waits says so."""
    main = main_chat(client)
    say(client, main, "hello")
    chat_approvals.ask(user.id, main, _card("call"), MILK[1])
    call = "call" if found else "gone"
    assert parked_approvals.answer_parked_call(db, user.id, main, call, "approve") is found
    if found:
        wait_until(lambda: _tasks(db) == ["Buy milk"])
        wait_until(lambda: model.turns[-1]["message"].endswith(GO_ON))
