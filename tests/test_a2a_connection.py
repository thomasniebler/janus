"""Questions to a paired Janus that cannot be called: it holds the connection, and the answers come back over it.

Both instances live in one database here, as two users: ``hosted`` is reachable, ``laptop`` connects to it. HTTP
between them goes through the real routes.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest

from janus import a2a_peer_runtime, a2a_server, database, delegation_service, models, security
from janus.agent_toolboxes import remote_agents
from janus.api import a2a as a2a_api
from janus.services import (
    a2a_client,
    a2a_connection_service,
    a2a_peer_questions,
    a2a_peer_service,
    a2a_pending_service,
    mcp_service,
)
from janus.services.a2a_service import A2AService
from janus.services.inbox_service import InboxService
from janus.worker_manager import WorkerManager
from janus.workers import a2a_connection

BASE = "https://janus.example.com"
FULL = json.dumps({"has_context": True, "pointer": "Mail from October", "answer": "Anna leads it."})

pytestmark = pytest.mark.usefixtures("file_database")


def _user(db, name) -> models.User:
    user = models.User(username=name, hashed_password=security.security_service.get_password_hash("secret"))
    db.add(user)
    db.commit()
    return user


class Pair:
    """The two instances, and the steps a test takes on each."""

    def __init__(self, db, client):
        """Pair them the usual way: the secret comes from the hosted side, the laptop adds it."""
        self.db, self.client = db, client
        self.offline = False
        self.status: int | None = None
        self.requests: list[dict] = []
        self.hosted, self.laptop = _user(db, "hosted"), _user(db, "laptop")
        created = a2a_peer_service.create_peer(
            db, self.hosted, name="My laptop", allowed_tool_ids=[], shareable=a2a_peer_runtime.shareable_tools()
        )
        self.peer, self.secret = created.peer, created.secret
        db.commit()

    def transport(self, request: httpx.Request) -> httpx.Response:
        """Carry the laptop's outgoing requests to the hosted instance's routes."""
        if self.offline:
            raise httpx.ConnectError("offline", request=request)
        if request.url.path == a2a_client.CONNECT_PATH:
            self.requests.append(json.loads(request.content))
            if self.status is not None:
                return httpx.Response(self.status)
        headers = {k: v for k, v in request.headers.items() if k in ("authorization", "content-type", "accept")}
        reply = self.client.request(request.method, request.url.path, content=request.content, headers=headers)
        return httpx.Response(reply.status_code, content=reply.content)

    def connect(self, *, tools=("core",), tier="full") -> a2a_connection.Link:
        """Add the hosted instance on the laptop and allow it to ask."""
        self.agent = A2AService(self.db).create_agent(
            self.laptop, name="Hosted", base_url=BASE, pairing_secret=self.secret
        )
        self.db.commit()
        self.allow(tools=tools, tier=tier)
        return a2a_connection.Link(self.agent.id, hold=0)

    def allow(self, *, enabled=True, tools=("core",), tier="full") -> models.A2APeer:
        """Set what the hosted instance may ask."""
        peer = a2a_connection_service.set_inbound(
            self.db,
            self.laptop,
            self.agent,
            enabled=enabled,
            allowed_tool_ids=list(tools),
            auto_tier=tier,
            shareable=a2a_peer_runtime.shareable_tools(),
        )
        self.db.commit()
        return peer

    def remote_agent(self) -> models.A2AAgent:
        """The laptop, as the hosted instance's chat sees it."""
        self.db.expire_all()
        return self.db.query(models.A2AAgent).filter(models.A2AAgent.user_id == self.hosted.id).one()

    def ask(self, text="Who leads the VPN migration?") -> a2a_client.AgentAnswer:
        """Ask from the hosted side without waiting for the laptop."""
        return a2a_connection_service.ask(self.db, self.remote_agent(), text, deadline_seconds=0)

    def check(self, task_id) -> a2a_client.AgentAnswer:
        """Look at a question from the hosted side."""
        return a2a_connection_service.check(self.db, self.remote_agent(), task_id)

    def questions(self) -> list[models.A2APeerQuestion]:
        """The questions the laptop recorded."""
        self.db.expire_all()
        return self.db.query(models.A2APeerQuestion).order_by(models.A2APeerQuestion.id).all()

    def finish(self, question, output=FULL) -> None:
        """Let the laptop's run end with ``output``."""
        record = self.db.query(models.RuntimeDelegation).filter_by(delegation_id=question.delegation_id).one()
        token = delegation_service.claim_delegation(self.db, record.id)
        header = "Model: m\nAuthorized tools: core\nTools invoked: get_current_time"
        delegation_service.complete_delegation(self.db, record.id, token, f"{header}\n\n{output}")

    def disconnect(self) -> None:
        """Make the laptop look like it was last seen some minutes ago."""
        self.remote_agent().connection_seen_at -= timedelta(minutes=5)
        self.db.commit()


@pytest.fixture
def pair(db, client, monkeypatch, testing_session_local):
    """A paired hosted instance and laptop, not connected yet."""
    monkeypatch.setattr(database, "SessionLocal", testing_session_local)
    monkeypatch.setattr(a2a_peer_runtime, "dispatch_delegation", lambda *_args: None)
    monkeypatch.setattr(mcp_service, "_resolved_addresses", lambda *_args: ["93.184.216.34"])
    monkeypatch.setattr(a2a_server, "rpc_url", lambda: f"{BASE}/api/a2a/rpc")
    monkeypatch.setattr(a2a_peer_service, "_failures", {})
    monkeypatch.setattr(a2a_connection, "time", SimpleNamespace(monotonic=time.monotonic, sleep=lambda _s: None))
    pair = Pair(db, client)
    monkeypatch.setattr(a2a_client, "_client", lambda: httpx.Client(transport=httpx.MockTransport(pair.transport)))
    return pair


# --- the way of a question ---------------------------------------------------------------------------------


def test_a_question_travels_to_the_connected_instance_and_the_answer_back(pair):
    """Collected, run with the laptop's own sharing, and answered; the laptop needs no reachable address."""
    link = pair.connect()
    assert a2a_connection.poll_once(link)
    agent = pair.remote_agent()
    assert (agent.name, agent.enabled, agent.base_url) == ("My laptop", True, "")
    assert a2a_connection_service.is_connected(agent)

    asked = pair.ask()
    assert asked.state == "submitted" and not asked.finished
    a2a_connection.poll_once(link)
    (question,) = pair.questions()
    assert question.question == "Who leads the VPN migration?" and question.user_id == pair.laptop.id
    record = pair.db.query(models.RuntimeDelegation).filter_by(delegation_id=question.delegation_id).one()
    assert record.allowed_tool_ids == ["core"]

    a2a_connection.poll_once(link)
    assert pair.check(asked.task_id).state == "working"
    pair.finish(question)
    a2a_connection.poll_once(link)
    answer = pair.check(asked.task_id)
    assert (answer.state, answer.text) == ("completed", "Anna leads it.")

    a2a_connection.poll_once(link)
    assert pair.requests[-1]["updates"] == []  # reported once


def test_while_a_question_runs_the_worker_looks_for_its_answer_often(pair):
    """A long poll would hold the finished answer back."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.ask()
    a2a_connection.poll_once(link)
    link.hold = 20
    pair.offline = True
    waits = []
    pair.transport = lambda request: waits.append(json.loads(request.content)["wait_seconds"]) or httpx.Response(500)
    with pytest.raises(a2a_client.A2AError):
        a2a_connection.poll_once(link)
    assert waits == [a2a_connection.WORKING_HOLD_SECONDS]


def test_the_first_poll_is_not_held(pair):
    """So the settings show within a moment that the connection works, also after an outage."""
    link = pair.connect()
    link.hold = 1
    a2a_connection.poll_once(link)
    a2a_connection.poll_once(link)
    assert [request["wait_seconds"] for request in pair.requests] == [0, 1]


def test_what_lies_above_the_tier_waits_for_the_owner_of_the_connected_instance(pair):
    """The laptop's owner approves in the usual inbox; only then does the text leave."""
    link = pair.connect(tier="pointer")
    a2a_connection.poll_once(link)
    asked = pair.ask()
    a2a_connection.poll_once(link)
    pair.finish(pair.questions()[0])
    a2a_connection.poll_once(link)

    waiting = pair.check(asked.task_id)
    assert waiting.state == a2a_client.AWAITING_APPROVAL_STATE
    assert "Anna" not in waiting.text and "October" not in waiting.text
    items = [item for item in InboxService(pair.db).list_items(pair.laptop) if item.kind == "peer_question"]
    assert [item.title for item in items] == ["Hosted asks"]

    a2a_peer_questions.approve(pair.db, pair.questions()[0])
    pair.db.commit()
    a2a_connection.poll_once(link)
    assert "Anna leads it." in pair.check(asked.task_id).text


def test_a_question_waits_while_the_other_instance_is_away_and_arrives_as_a_conversation(pair):
    """Chat is told at once; after the reconnect the late answer is due immediately."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.disconnect()
    started = time.monotonic()
    asked = A2AService(pair.db).ask(pair.remote_agent(), "Anything new?")
    assert asked.state == a2a_client.NOT_CONNECTED_STATE and time.monotonic() - started < 5
    assert "not connected right now" in remote_agents.format_pending("My laptop", asked)
    row = a2a_pending_service.track(pair.db, pair.remote_agent(), asked.task_id, "Anything new?")
    row.next_check_at += timedelta(hours=1)
    pair.db.commit()

    a2a_connection.poll_once(link)
    pair.finish(pair.questions()[0])
    a2a_connection.poll_once(link)
    assert a2a_pending_service.poll_due(database.SessionLocal) == 1
    pair.db.expire_all()
    conversation = pair.db.query(models.Conversation).filter_by(user_id=pair.hosted.id, is_main=False).one()
    assert conversation.unread and "Anna leads it." in conversation.messages[0].content


def test_a_question_that_waited_too_long_is_neither_delivered_nor_answered(pair):
    """After eight days the asking side has given up."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    asked = pair.ask()
    row = pair.db.query(models.A2AConnectionQuestion).one()
    row.expires_at = a2a_connection_service._now() - timedelta(minutes=1)
    pair.db.commit()
    a2a_connection.poll_once(link)
    assert pair.questions() == []
    a2a_connection_service.receive(
        pair.db, pair.peer, [a2a_connection_service.Update(asked.task_id, "completed", "late")]
    )
    assert pair.check(asked.task_id).text == ""


def test_a_lost_report_does_not_start_the_question_twice(pair):
    """The question is handed out again until the laptop confirms it, and recognized there by its id."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    asked = pair.ask()
    a2a_connection.poll_once(link)
    pair.offline = True
    with pytest.raises(a2a_client.A2AError):
        a2a_connection.poll_once(link)
    pair.offline = False
    pair.questions()[0].remote_state = "working"  # the laptop believes it reported, the hosted side never heard
    pair.db.commit()

    restarted = a2a_connection.Link(pair.agent.id, hold=0)
    a2a_connection.poll_once(restarted)
    assert len(pair.questions()) == 1
    a2a_connection.poll_once(restarted)
    assert pair.check(asked.task_id).state == "working"


# --- what the connected instance refuses ---------------------------------------------------------------------


def test_nothing_ticked_refuses_every_question(pair):
    """The asking side learns why, and no task runs."""
    link = pair.connect(tools=())
    a2a_connection.poll_once(link)
    asked = pair.ask()
    a2a_connection.poll_once(link)
    a2a_connection.poll_once(link)
    answer = pair.check(asked.task_id)
    assert answer.state == "rejected" and "not allowed to read anything" in answer.text
    assert pair.questions() == [] and link.refused == []


def test_the_daily_limit_applies_and_a_busy_instance_tries_again(pair, monkeypatch):
    """Busy is temporary: the question stays queued instead of being refused."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    monkeypatch.setattr(delegation_service, "MAX_ACTIVE_DELEGATIONS_PER_OWNER", 1)
    first, second = pair.ask("First?"), pair.ask("Second?")
    a2a_connection.poll_once(link)
    assert [question.question for question in pair.questions()] == ["First?"]
    pair.finish(pair.questions()[0])
    a2a_connection.poll_once(link)
    assert pair.check(first.task_id).state == "completed"
    assert [question.question for question in pair.questions()] == ["First?", "Second?"]

    monkeypatch.setattr(a2a_peer_service, "MAX_QUESTIONS_PER_PEER_PER_DAY", 2)
    third = pair.ask("Third?")
    a2a_connection.poll_once(link)
    a2a_connection.poll_once(link)
    assert pair.check(third.task_id).state == "rejected"
    assert pair.check(second.task_id).state == "working"


@pytest.mark.parametrize(
    "item", ["text", {}, {"id": 5, "question": "x"}, {"id": "x" * 65, "question": "x"}, {"id": "", "question": "x"}]
)
def test_unusable_items_from_the_other_side_are_ignored(pair, item):
    """Nothing the remote sends can break the worker."""
    pair.connect()
    assert a2a_connection._accept(pair.db, pair.peer, item) == (None, False)


@pytest.mark.parametrize("text", [None, " ", "x" * 4001])
def test_unusable_questions_are_refused(pair, text):
    """The asking side gets an end state instead of waiting eight days."""
    refusal, later = a2a_connection._accept(pair.db, pair.peer, {"id": "q", "question": text})
    assert refusal.state == "rejected" and not later


# --- control -------------------------------------------------------------------------------------------------


def test_switching_off_ends_the_connection_and_sends_nothing_more(pair):
    """Also for an answer that finished in the meantime."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.ask()
    a2a_connection.poll_once(link)
    pair.finish(pair.questions()[0])
    pair.allow(enabled=False)
    before = len(pair.requests)
    assert not a2a_connection.poll_once(link)
    a2a_connection.connection_worker(pair.agent.id)  # returns at once
    assert len(pair.requests) == before
    assert a2a_connection_service.connecting_agent_ids(pair.db) == []


def test_switching_off_during_a_held_poll_drops_what_it_brings(pair):
    """The owner's choice counts from the moment it was made."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.ask()
    carry = pair.transport

    def switch_off_meanwhile(request):
        reply = carry(request)
        pair.allow(enabled=False)
        return reply

    pair.transport = switch_off_meanwhile
    assert not a2a_connection.poll_once(link)
    assert pair.questions() == []


@pytest.mark.parametrize("change", ["base_url", "base_url_and_secret", "clear"])
def test_permission_does_not_follow_to_another_host_or_without_the_pairing(pair, change):
    """What the owner allowed was meant for the paired instance."""
    pair.connect()
    changes = {
        "base_url": {"base_url": "https://other.example.com"},
        "base_url_and_secret": {"base_url": "https://other.example.com", "pairing_secret": pair.secret},
        "clear": {"pairing_secret": None},
    }[change]
    A2AService(pair.db).update_agent(pair.agent, changes)
    assert a2a_connection_service.inbound_peer(pair.db, pair.agent).enabled is False


def test_a_new_secret_on_the_reachable_side_ends_the_connection(pair):
    """Until the new secret is entered on the connecting side."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    new_secret = a2a_peer_service.rotate_secret(pair.db, pair.peer)
    pair.db.commit()
    with pytest.raises(a2a_client.A2AAuthError):
        a2a_connection.poll_once(link)
    A2AService(pair.db).update_agent(pair.agent, {"pairing_secret": new_secret})
    pair.db.commit()
    assert a2a_connection.poll_once(link)


def test_the_peer_behind_a_connection_cannot_call_in_and_is_no_ordinary_peer(pair):
    """It has no usable secret, does not publish the agent card, and is managed at the remote agent."""
    pair.connect()
    inbound = a2a_connection_service.inbound_peer(pair.db, pair.agent)
    assert a2a_peer_service.list_peers(pair.db, pair.laptop) == []
    assert a2a_peer_service.get_peer(pair.db, pair.laptop, inbound.id) is None
    pair.peer.enabled = False
    pair.db.flush()
    assert not a2a_peer_service.has_enabled_peer(pair.db)


def test_a_connected_agent_has_no_address_and_can_be_switched_off(pair):
    """The hosted owner may rename it or switch it off; it stays off when the laptop polls again."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    service, agent = A2AService(pair.db), pair.remote_agent()
    with pytest.raises(a2a_client.A2AError, match="connects by itself"):
        service.update_agent(agent, {"base_url": BASE})
    service.update_agent(agent, {"enabled": False, "name": "Notebook"})
    assert service.refresh(agent) is agent
    pair.db.commit()
    a2a_connection.poll_once(link)
    agent = pair.remote_agent()
    assert (agent.enabled, agent.name) == (False, "Notebook")
    assert service.offered_agents(pair.hosted) == []
    with pytest.raises(a2a_client.A2AError, match="switched off"):
        service.ask(agent, "Hello?")


def test_a_connected_agent_is_offered_in_chat_and_names_the_way_the_prompt_takes(pair):
    """It asks for approval like every remote agent."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    (entry,) = remote_agents.remote_agent_entries(pair.db, pair.hosted)
    assert entry.confirmation == "required"
    assert "over its own connection" in entry.approval_reason


def test_deleting_either_side_leaves_nothing_behind(pair):
    """SQLite reuses ids, so a later row must not inherit questions, agents or permissions."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.ask()
    a2a_connection.poll_once(link)
    a2a_peer_service.delete_peer(pair.db, pair.peer)
    pair.db.commit()
    assert pair.db.query(models.A2AConnectionQuestion).count() == 0
    assert pair.db.query(models.A2AAgent).filter_by(user_id=pair.hosted.id).count() == 0
    A2AService(pair.db).delete_agent(pair.agent)
    pair.db.commit()
    assert pair.db.query(models.A2APeer).count() == 0 and pair.questions() == []


def test_deleting_a_user_deletes_the_questions_waiting_for_their_peers(pair):
    """Same reason."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.ask()
    A2AService(pair.db).delete_all_for_user(pair.hosted.id)
    assert pair.db.query(models.A2AConnectionQuestion).count() == 0


def test_too_many_waiting_questions_are_refused(pair, monkeypatch):
    """A laptop that never comes back cannot pile them up."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    monkeypatch.setattr(a2a_connection_service, "MAX_WAITING_PER_PEER", 1)
    pair.ask()
    with pytest.raises(a2a_client.A2AError, match="already wait"):
        pair.ask()


def test_a_peer_reports_only_on_its_own_questions(pair):
    """And a settled answer cannot be replaced."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    asked = pair.ask()
    other = a2a_peer_service.create_peer(
        pair.db, pair.hosted, name="Other", allowed_tool_ids=[], shareable=a2a_peer_runtime.shareable_tools()
    ).peer
    update = a2a_connection_service.Update
    a2a_connection_service.receive(pair.db, other, [update(asked.task_id, "completed", "forged")])
    pair.db.commit()
    row = pair.db.query(models.A2AConnectionQuestion).one()
    assert row.state == "queued"
    a2a_connection_service.receive(pair.db, pair.peer, [update(asked.task_id, "completed", "real")])
    a2a_connection_service.receive(pair.db, pair.peer, [update(asked.task_id, "completed", "changed")])
    assert row.text == "real"


# --- the worker's error handling -------------------------------------------------------------------------------


def test_the_worker_shows_why_it_is_offline_and_recovers(pair, monkeypatch):
    """The settings show the reason while it retries, and it goes away with the next good poll."""
    link = pair.connect()
    pair.offline = True
    pauses = []

    def pause(agent_id, seconds):
        pauses.append(seconds)
        pair.db.expire_all()
        agent = pair.db.get(models.A2AAgent, agent_id)
        assert agent.connection_error == "the remote agent could not be reached"
        assert not a2a_connection_service.is_connected(agent)
        if len(pauses) == 3:
            pair.offline = False

    polls = []
    real_poll = a2a_connection.poll_once

    def poll(current):
        polls.append(current)
        current.hold = 0
        return real_poll(current) if len(polls) < 5 else False

    monkeypatch.setattr(a2a_connection, "_pause", pause)
    monkeypatch.setattr(a2a_connection, "poll_once", poll)
    a2a_connection.connection_worker(link.agent_id)
    assert pauses == [2.0, 4.0, 8.0]
    pair.db.expire_all()
    assert pair.agent.connection_error is None and pair.agent.connection_seen_at is not None


def test_an_instance_without_this_feature_is_named_and_rarely_asked(pair):
    """An older Janus answers 404."""
    link = pair.connect()
    pair.status = 404
    with pytest.raises(a2a_client.A2ANotFoundError, match="update it") as caught:
        a2a_connection.poll_once(link)
    assert a2a_connection._backoff(link, caught.value, 0.1) == a2a_connection.SLOW_BACKOFF_SECONDS


def test_a_proxy_that_cuts_long_requests_gets_shorter_ones():
    """Down to a floor; a quick failure says nothing about the hold time."""
    link = a2a_connection.Link(1)
    a2a_connection._backoff(link, a2a_client.A2AError("HTTP 504"), 0.2)
    assert link.hold == 20
    for expected in (10, 5, 5):
        a2a_connection._backoff(link, a2a_client.A2AError("HTTP 504"), 10)
        assert link.hold == expected
    for _ in range(10):
        pause = a2a_connection._backoff(link, a2a_client.A2AError("down"), 0.1)
    assert pause == a2a_connection.MAX_BACKOFF_SECONDS


def test_a_settings_change_ends_the_pause(pair, monkeypatch):
    """A new secret must not wait out the slow retry."""
    pair.connect()
    a2a_connection._record_failure(pair.agent.id, "refused")
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            pair.db.expire_all()
            pair.agent.connection_error = None
            pair.db.commit()

    monkeypatch.setattr(a2a_connection.time, "sleep", sleep)
    a2a_connection._pause(pair.agent.id, 300)
    assert len(sleeps) == 3


# --- the endpoint -------------------------------------------------------------------------------------------


def _token(pair) -> dict[str, str]:
    issued = a2a_peer_service.exchange_secret(pair.db, pair.secret, client_key="t")
    pair.db.commit()
    return {"authorization": f"Bearer {issued.token}"}


def test_the_endpoint_needs_a_peer_token_and_a_valid_body(pair, client):
    """Nothing is created for a request that is refused."""
    assert client.post("/api/a2a/connect", json={}).status_code == 401
    headers = _token(pair)
    assert client.post("/api/a2a/connect", json={"wait_seconds": 21}, headers=headers).status_code == 422
    bad_state = {"updates": [{"id": "x", "state": "queued"}]}
    assert client.post("/api/a2a/connect", json=bad_state, headers=headers).status_code == 422
    too_big = b" " * (512 * 1024 + 1)
    assert client.post("/api/a2a/connect", content=too_big, headers=headers).status_code == 413
    assert pair.db.query(models.A2AAgent).count() == 0
    reply = client.post("/api/a2a/connect", json={}, headers=headers)
    assert (reply.status_code, reply.json()) == (200, {"questions": []})


@pytest.mark.parametrize("event", ["question", "newer_poll", "shutdown", "switched_off"])
def test_a_held_poll_ends_early_when_something_happens(pair, client, monkeypatch, event):
    """A question, a newer poll, a restart or a cut-off peer: none waits for the end of the hold."""
    headers = _token(pair)
    client.post("/api/a2a/connect", json={}, headers=headers)
    stopping = threading.Event()
    monkeypatch.setattr(a2a_connection_service.holds, "stopping", stopping.is_set)
    replies = []

    def hold():
        started = time.monotonic()
        reply = client.post("/api/a2a/connect", json={"wait_seconds": 20}, headers=headers)
        replies.append((reply, time.monotonic() - started))

    before = a2a_connection_service.holds.begin(pair.peer.id)
    thread = threading.Thread(target=hold)
    thread.start()
    waited = threading.Event()
    while a2a_connection_service.holds.ended(pair.peer.id, before) is False:
        waited.wait(0.05)
    waited.wait(0.3)
    if event == "question":
        pair.ask("Now?")
    elif event == "newer_poll":
        a2a_connection_service.holds.begin(pair.peer.id)
    elif event == "shutdown":
        stopping.set()
    else:
        a2a_peer_service.update_peer(pair.db, pair.peer, enabled=False)
        pair.db.commit()
        a2a_connection_service.holds.notify(pair.peer.id)
    thread.join(timeout=10)
    ((reply, took),) = replies
    assert took < 8
    if event == "switched_off":
        assert reply.status_code == 401
    else:
        assert [item["question"] for item in reply.json()["questions"]] == (["Now?"] if event == "question" else [])


def test_settings_api_allows_and_shows_the_connection(pair, client, monkeypatch):
    """The owner switches it on per remote agent; only shareable tools are accepted."""
    started = []
    monkeypatch.setattr(a2a_api.a2a_connection, "start_connection_worker", started.append)
    login = client.post("/api/auth/login", json={"username": "laptop", "password": "secret"})
    client.headers[security.CSRF_HEADER_NAME] = login.json()["csrf_token"]
    pair.agent = A2AService(pair.db).create_agent(pair.laptop, name="Hosted", base_url=BASE, pairing_secret=pair.secret)
    static = A2AService(pair.db).create_agent(pair.laptop, name="Static", base_url=BASE, token="abc")
    pair.db.commit()
    url = f"/api/tools/a2a-agents/{pair.agent.id}/inbound"
    choice = {"enabled": True, "allowed_tool_ids": ["core"], "auto_tier": "existence"}

    assert client.put(url, json={**choice, "allowed_tool_ids": ["shell"]}).status_code == 422
    assert client.put(f"/api/tools/a2a-agents/{static.id}/inbound", json=choice).status_code == 422
    body = client.put(url, json=choice).json()
    assert body["inbound"] == choice and body["connected"] is False and started == [pair.agent.id]
    assert "secret" not in json.dumps(body["inbound"])
    assert client.put(url, json={**choice, "enabled": False}).json()["inbound"]["enabled"] is False
    assert started == [pair.agent.id]


def test_a_connected_agent_cannot_be_deleted_on_its_own(pair, client):
    """The next poll would bring it back: unpair the peer instead."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    login = client.post("/api/auth/login", json={"username": "hosted", "password": "secret"})
    client.headers[security.CSRF_HEADER_NAME] = login.json()["csrf_token"]
    (listed,) = client.get("/api/tools/a2a-agents").json()
    assert listed["connects_itself"] is True and listed["connected"] is True and listed["rpc_url"] is None
    assert client.delete(f"/api/tools/a2a-agents/{listed['id']}").status_code == 409


def test_workers_start_for_every_wanted_connection_once(pair, monkeypatch):
    """At startup and on each scheduler tick; a running worker is left alone."""

    class Manager:
        def __init__(self):
            self.started = []

        def status(self):
            return {label: {"alive": True} for label, _args in self.started}

        def start(self, label, _target, args):
            self.started.append((label, args))

    manager = Manager()
    monkeypatch.setattr(a2a_connection, "worker_manager", manager)
    pair.connect()
    a2a_connection.start_all_connection_workers()
    a2a_connection.start_all_connection_workers()
    assert manager.started == [(f"a2a-connection:{pair.agent.id}", (pair.agent.id,))]


@pytest.mark.parametrize("change", [{"base_url": "https://other.example.com"}, {"pairing_secret": None}])
def test_an_answer_for_the_old_host_is_never_reported_to_the_next_one(pair, change):
    """Allowing the new host reuses the same peer; the old questions must not come along."""
    link = pair.connect(tier="full")
    a2a_connection.poll_once(link)
    pair.ask()
    a2a_connection.poll_once(link)
    A2AService(pair.db).update_agent(pair.agent, {**change})
    pair.db.commit()
    A2AService(pair.db).update_agent(pair.agent, {"pairing_secret": pair.secret})
    pair.db.commit()
    pair.finish(pair.questions()[0])
    pair.allow(tier="none")
    before = len(pair.requests)
    a2a_connection.poll_once(a2a_connection.Link(pair.agent.id, hold=0))
    assert [request["updates"] for request in pair.requests[before:]] == [[]]


def test_a_question_of_the_old_host_is_dropped_when_the_agent_moves_during_a_poll(pair):
    """Even when the owner has already allowed the new host."""
    link = pair.connect()
    a2a_connection.poll_once(link)
    pair.ask()
    carry = pair.transport

    def move_meanwhile(request):
        reply = carry(request)
        if request.url.path == a2a_client.CONNECT_PATH:
            pair.transport = carry
            changes = {"base_url": "https://other.example.com", "pairing_secret": pair.secret}
            A2AService(pair.db).update_agent(pair.agent, changes)
            pair.allow()
        return reply

    pair.transport = move_meanwhile
    assert a2a_connection.poll_once(link)
    assert pair.questions() == []


def test_a_connection_ended_by_the_owner_is_not_treated_as_a_crash(pair, monkeypatch):
    """The supervisor restarts workers that return, and logs an error each time."""
    manager = WorkerManager(start_supervisor=False)
    monkeypatch.setattr(a2a_connection, "worker_manager", manager)
    pair.connect()
    pair.allow(enabled=False)
    a2a_connection.start_connection_worker(pair.agent.id)
    state = manager._workers[f"a2a-connection:{pair.agent.id}"]
    state.thread.join(timeout=10)
    assert state.stopped and state.error_queue.empty()
