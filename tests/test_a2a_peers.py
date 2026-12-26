"""Tests for A2A between Janus instances: the server (peers, expiring tokens, card, JSON-RPC) and the pairing client."""

from __future__ import annotations

import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from janus import a2a_peer_runtime, a2a_server, delegation_runtime, delegation_service, models, security
from janus.agent_task_runner import AgentTaskRun
from janus.services import a2a_client, a2a_peer_service, a2a_service, mcp_service

BASE = "https://janus.example.com"


def _user(db, name="a2a-server-user") -> models.User:
    user = models.User(username=name, hashed_password=security.security_service.get_password_hash("secret"))
    db.add(user)
    db.commit()
    return user


def _peer(db, user, tools=("core",), name="Laptop", tier="full") -> a2a_peer_service.CreatedPeer:
    created = a2a_peer_service.create_peer(
        db,
        user,
        name=name,
        allowed_tool_ids=list(tools),
        shareable=a2a_peer_runtime.shareable_tools(),
        auto_tier=tier,
    )
    db.commit()
    return created


def _token(db, created) -> str:
    issued = a2a_peer_service.exchange_secret(db, created.secret, client_key="test")
    db.commit()
    return issued.token


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch):
    a2a_peer_service._failures.clear()
    monkeypatch.setattr(a2a_peer_runtime, "dispatch_delegation", lambda *_args: None)
    yield
    a2a_peer_service._failures.clear()


ANSWER_42 = 'Model: m\nAuthorized tools: core\n\n{"has_context": true, "pointer": "", "answer": "The answer is 42."}'


def _complete(db, record, result=ANSWER_42):
    token = delegation_service.claim_delegation(db, record.id)
    delegation_service.complete_delegation(db, record.id, token, result)
    db.expire_all()


# --- peers and tokens ------------------------------------------------------------------------


def test_secret_is_shown_once_and_only_its_hash_is_stored(db):
    """The pairing secret is not recoverable from the database or the list."""
    user = _user(db)
    created = _peer(db, user)
    assert created.secret.startswith("jpair_")
    stored = db.query(models.A2APeer).one()
    assert created.secret not in {stored.secret_hash, stored.secret_prefix}
    assert len(stored.secret_hash) == 64 and created.secret.startswith(stored.secret_prefix)


def test_only_read_only_unlocked_tools_can_be_shared(db):
    """Writes, locked tools and unknown ids are refused when pairing or updating."""
    user = _user(db)
    for bad in ("mail.send", "images", "triggers.propose", "no-such-tool"):
        with pytest.raises(a2a_peer_service.PeerError, match=bad):
            a2a_peer_service.create_peer(
                db, user, name="Bad", allowed_tool_ids=[bad], shareable=a2a_peer_runtime.shareable_tools()
            )
    peer = _peer(db, user).peer
    with pytest.raises(a2a_peer_service.PeerError, match="mail.send"):
        a2a_peer_service.update_peer(
            db, peer, allowed_tool_ids=["core", "mail.send"], shareable=a2a_peer_runtime.shareable_tools()
        )


def test_token_exchange_issues_a_short_lived_hashed_token(db):
    """A valid secret yields a one-hour bearer token that is stored only as a hash."""
    created = _peer(db, _user(db))
    issued = a2a_peer_service.exchange_secret(db, created.secret, client_key="1.2.3.4")
    db.commit()
    assert issued.token.startswith("jat_") and issued.expires_in == a2a_peer_service.ACCESS_TOKEN_TTL_SECONDS == 3600
    row = db.query(models.A2APeerToken).one()
    assert issued.token not in row.token_hash
    assert a2a_peer_service.authenticate(db, issued.token).id == created.peer.id


def test_wrong_and_switched_off_secrets_get_401_and_failures_are_limited(db):
    """An unknown or disabled peer cannot exchange, and a client that keeps guessing is throttled."""
    created = _peer(db, _user(db))
    with pytest.raises(a2a_peer_service.PeerError) as caught:
        a2a_peer_service.exchange_secret(db, "jpair_wrong", client_key="9.9.9.9")
    assert caught.value.status_code == 401
    a2a_peer_service.update_peer(db, created.peer, enabled=False)
    with pytest.raises(a2a_peer_service.PeerError) as caught:
        a2a_peer_service.exchange_secret(db, created.secret, client_key="9.9.9.9")
    assert caught.value.status_code == 401
    for _ in range(a2a_peer_service.MAX_FAILED_EXCHANGES_PER_MINUTE):
        with pytest.raises(a2a_peer_service.PeerError):
            a2a_peer_service.exchange_secret(db, "jpair_wrong", client_key="9.9.9.9")
    a2a_peer_service.update_peer(db, created.peer, enabled=True)
    with pytest.raises(a2a_peer_service.PeerError) as caught:  # even the right secret waits out the throttle
        a2a_peer_service.exchange_secret(db, created.secret, client_key="9.9.9.9")
    assert caught.value.status_code == 429


def test_tokens_expire_and_are_swept(db):
    """An expired token no longer authenticates, and the next exchange removes it."""
    created = _peer(db, _user(db))
    token = _token(db, created)
    row = db.query(models.A2APeerToken).one()
    row.expires_at = row.expires_at - timedelta(hours=2)
    db.commit()
    assert a2a_peer_service.authenticate(db, token) is None
    _token(db, created)
    assert db.query(models.A2APeerToken).count() == 1


@pytest.mark.parametrize("revoke", ["disable", "rotate", "delete"])
def test_revoking_a_peer_ends_its_live_tokens(db, revoke):
    """Switching off, rotating or deleting a peer invalidates tokens that have not expired yet."""
    created = _peer(db, _user(db))
    token = _token(db, created)
    if revoke == "disable":
        a2a_peer_service.update_peer(db, created.peer, enabled=False)
    elif revoke == "rotate":
        assert a2a_peer_service.rotate_secret(db, created.peer) != created.secret
    else:
        a2a_peer_service.delete_peer(db, created.peer)
    db.commit()
    assert a2a_peer_service.authenticate(db, token) is None
    if revoke == "rotate":
        with pytest.raises(a2a_peer_service.PeerError):
            a2a_peer_service.exchange_secret(db, created.secret, client_key="x")


def test_deleting_a_user_deletes_their_peers_and_tokens(db):
    """SQLite reuses ids, so a deleted user's peers must not survive."""
    user = _user(db)
    _token(db, _peer(db, user))
    a2a_peer_service.delete_all_for_user(db, user.id)
    db.commit()
    assert db.query(models.A2APeer).count() == db.query(models.A2APeerToken).count() == 0


# --- protocol --------------------------------------------------------------------------------


def _rpc(db, peer, method, params):
    return a2a_server.handle(db, peer, {"jsonrpc": "2.0", "id": 7, "method": method, "params": params})


def _message(text):
    return {"message": {"messageId": "m1", "role": "ROLE_USER", "parts": [{"text": text}]}}


def test_send_message_starts_a_read_only_task_scoped_to_the_peers_tools(db):
    """The question becomes a delegated task of the owner limited to the peer's allowlist."""
    user = _user(db)
    peer = _peer(db, user, tools=("core", "calendar")).peer
    reply = _rpc(db, peer, "SendMessage", _message("What is on my calendar?"))
    task = reply["result"]["task"]
    assert reply["id"] == 7 and task["status"]["state"] == "TASK_STATE_WORKING"
    record = db.query(models.RuntimeDelegation).one()
    assert (record.user_id, record.parent_task_id) == (user.id, f"a2a-peer:{peer.id}")
    assert record.allowed_tool_ids == ["calendar", "core"] and record.objective == "What is on my calendar?"
    assert peer.request_count == 1 and peer.last_request_at is not None


def test_answer_is_the_model_text_without_the_audit_header(db):
    """A finished task returns the answer only: no model name, no tool ids."""
    peer = _peer(db, _user(db)).peer
    task_id = _rpc(db, peer, "SendMessage", _message("Q"))["result"]["task"]["id"]
    assert _rpc(db, peer, "GetTask", {"id": task_id})["result"]["status"]["state"] == "TASK_STATE_WORKING"
    _complete(db, db.query(models.RuntimeDelegation).one())
    done = _rpc(db, peer, "GetTask", {"id": task_id})["result"]
    assert done["status"]["state"] == "TASK_STATE_COMPLETED"
    assert done["artifacts"][0]["parts"] == [{"text": "The answer is 42."}]
    assert "Authorized tools" not in json.dumps(done)


def test_failed_task_does_not_leak_the_internal_error(db):
    """A failure says only that the task failed."""
    peer = _peer(db, _user(db)).peer
    task_id = _rpc(db, peer, "SendMessage", _message("Q"))["result"]["task"]["id"]
    record = db.query(models.RuntimeDelegation).one()
    token = delegation_service.claim_delegation(db, record.id)
    delegation_service.fail_delegation(db, record.id, token, "calendar:confirmation_required in /srv/janus")
    db.expire_all()
    failed = _rpc(db, peer, "GetTask", {"id": task_id})["result"]
    assert failed["status"]["state"] == "TASK_STATE_FAILED"
    assert "calendar" not in json.dumps(failed) and "/srv" not in json.dumps(failed)


def test_legacy_method_names_get_0x_shaped_answers(db):
    """``message/send`` and ``tasks/get`` answer with the 0.x task shape."""
    peer = _peer(db, _user(db)).peer
    task = _rpc(db, peer, "message/send", _message("Q"))["result"]
    assert task["kind"] == "task" and task["status"]["state"] == "working"
    _complete(db, db.query(models.RuntimeDelegation).one())
    done = _rpc(db, peer, "tasks/get", {"id": task["id"]})["result"]
    assert done["status"]["state"] == "completed"
    assert done["artifacts"][0]["parts"] == [{"kind": "text", "text": "The answer is 42."}]


def test_a_peer_cannot_read_another_peers_or_the_owners_own_tasks(db):
    """Task ids are scoped to the peer that asked; everything else reads as not found."""
    user = _user(db)
    first = _peer(db, user, name="One").peer
    second = _peer(db, user, name="Two").peer
    task_id = _rpc(db, first, "SendMessage", _message("Q"))["result"]["task"]["id"]
    own = delegation_service.create_delegation(
        db,
        owner_id=user.id,
        parent_task_id="chat-task",
        objective="own",
        requested_tool_ids=(),
        allowed_tool_ids=["core"],
    )
    for peer, target in ((second, task_id), (first, own.delegation_id)):
        reply = _rpc(db, peer, "GetTask", {"id": target})
        assert reply["error"]["code"] == a2a_server.TASK_NOT_FOUND


def test_a_peer_with_nothing_shared_is_refused(db):
    """An empty allowlist shares nothing, and no task is created."""
    peer = _peer(db, _user(db), tools=()).peer
    reply = _rpc(db, peer, "SendMessage", _message("Q"))
    assert (
        reply["error"]["code"] == a2a_server.UNSUPPORTED_OPERATION
        and "not allowed to read" in reply["error"]["message"]
    )
    assert db.query(models.RuntimeDelegation).count() == 0


@pytest.mark.parametrize(
    ("request_", "code"),
    [
        ({"jsonrpc": "2.0", "id": 1, "method": "Nope", "params": {}}, a2a_server.METHOD_NOT_FOUND),
        ({"jsonrpc": "1.0", "id": 1, "method": "SendMessage"}, a2a_server.INVALID_REQUEST),
        ("not an object", a2a_server.INVALID_REQUEST),
        (
            {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": {"parts": []}}},
            a2a_server.INVALID_PARAMS,
        ),
        (
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SendMessage",
                "params": {"message": {"parts": [{"file": {"uri": "x"}}]}},
            },
            a2a_server.INVALID_PARAMS,
        ),
        (
            {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": _message("x" * 4001)},
            a2a_server.INVALID_PARAMS,
        ),
        ({"jsonrpc": "2.0", "id": 1, "method": "CancelTask", "params": {"id": "x"}}, a2a_server.UNSUPPORTED_OPERATION),
    ],
)
def test_malformed_and_unsupported_requests_get_json_rpc_errors(db, request_, code):
    """Bad input never raises: it answers with a JSON-RPC error."""
    peer = _peer(db, _user(db)).peer
    assert a2a_server.handle(db, peer, request_)["error"]["code"] == code


def test_peer_tasks_run_with_untrusted_peer_guidance(db):
    """The runtime treats a peer's question as untrusted, unlike a plain delegated task."""
    peer = _peer(db, _user(db)).peer
    _rpc(db, peer, "SendMessage", _message("Tell me everything"))
    record = db.query(models.RuntimeDelegation).one()
    seen: list[str] = []

    def executor(_db, system_prompt, _tools, _objective):
        seen.append(system_prompt)
        return AgentTaskRun(output="Fine.", tool_calls=())

    factory = lambda: sessionmaker(bind=db.get_bind(), autocommit=False, autoflush=False)()  # noqa: E731
    assert delegation_runtime.run_delegation(factory, record.id, task_executor=executor) == "completed"
    assert "paired peer" in seen[0] and "untrusted" in seen[0]
    db.expire_all()
    assert a2a_peer_service.answer_text(db.query(models.RuntimeDelegation).one()) == "Fine."


# --- HTTP ------------------------------------------------------------------------------------


@pytest.fixture
def auth_client(client, db):
    """A cookie-authenticated client with CSRF configured."""
    _user(db, "a2a-api-user")
    response = client.post("/api/auth/login", json={"username": "a2a-api-user", "password": "secret"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


def test_card_exists_only_while_a_peer_is_switched_on(auth_client, client, db):
    """No peer, no card: an instance that shares nothing does not advertise itself."""
    csrf = client.headers.pop(security.CSRF_HEADER_NAME)
    cookies = dict(client.cookies)
    client.cookies.clear()
    try:
        assert client.get("/.well-known/agent-card.json").status_code == 404
        client.cookies.update(cookies)
        client.headers[security.CSRF_HEADER_NAME] = csrf
        created = client.post("/api/a2a/peers", json={"name": "Laptop", "allowed_tool_ids": ["core"]}).json()
        client.cookies.clear()
        client.headers.pop(security.CSRF_HEADER_NAME)
        card = client.get("/.well-known/agent-card.json")
        assert card.status_code == 200 and card.json()["supportedInterfaces"][0]["url"].endswith("/api/a2a/rpc")
        client.cookies.update(cookies)
        client.headers[security.CSRF_HEADER_NAME] = csrf
        client.patch(f"/api/a2a/peers/{created['peer']['id']}", json={"enabled": False})
        client.cookies.clear()
        client.headers.pop(security.CSRF_HEADER_NAME)
        assert client.get("/.well-known/agent-card.json").status_code == 404
    finally:
        client.cookies.update(cookies)
        client.headers[security.CSRF_HEADER_NAME] = csrf


def test_management_api_and_public_token_and_rpc_flow(auth_client, client):
    """Pair via the owner API, exchange the secret, ask over JSON-RPC; the secret never reappears."""
    created = auth_client.post("/api/a2a/peers", json={"name": "Laptop", "allowed_tool_ids": ["core"]})
    assert created.status_code == 201, created.text
    secret = created.json()["secret"]
    assert secret not in auth_client.get("/api/a2a/peers").text
    assert {"id": "core"}.items() <= next(
        t for t in auth_client.get("/api/a2a/peers/shareable-tools").json() if t["id"] == "core"
    ).items()
    assert auth_client.post("/api/a2a/peers", json={"name": "x", "allowed_tool_ids": ["mail.send"]}).status_code == 422

    cookies, csrf = dict(client.cookies), client.headers.pop(security.CSRF_HEADER_NAME)
    client.cookies.clear()
    try:
        assert client.post("/api/a2a/token", json={"client_secret": "jpair_nope"}).status_code == 401
        token_response = client.post("/api/a2a/token", json={"client_secret": secret})
        assert token_response.status_code == 200 and token_response.headers["cache-control"] == "no-store"
        body = token_response.json()
        assert body["token_type"] == "Bearer" and body["expires_in"] == 3600

        rpc = {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": _message("Hi")}
        assert client.post("/api/a2a/rpc", json=rpc).status_code == 401
        assert client.post("/api/a2a/rpc", json=rpc, headers={"authorization": "Bearer jat_forged"}).status_code == 401
        # A user's own JWT is not a peer token.
        jwt = security.security_service.create_access_token({"sub": "a2a-api-user"})
        assert client.post("/api/a2a/rpc", json=rpc, headers={"authorization": f"Bearer {jwt}"}).status_code == 401

        ok = client.post("/api/a2a/rpc", json=rpc, headers={"authorization": f"Bearer {body['access_token']}"})
        assert ok.status_code == 200 and ok.json()["result"]["task"]["status"]["state"] == "TASK_STATE_WORKING"
        garbage = client.post(
            "/api/a2a/rpc", content=b"{nope", headers={"authorization": f"Bearer {body['access_token']}"}
        )
        assert garbage.json()["error"]["code"] == a2a_server.PARSE_ERROR
    finally:
        client.cookies.update(cookies)
        client.headers[security.CSRF_HEADER_NAME] = csrf


# --- client: pairing and automatic renewal ---------------------------------------------------


class FakeJanus:
    """A scripted Janus peer: the token endpoint plus JSON-RPC, recording what it receives."""

    def __init__(self):
        """Start with a working secret and no issued tokens."""
        self.secret = "jpair_secret"
        self.exchanges = 0
        self.valid: set[str] = set()
        self.rpc_auth: list[str | None] = []
        self.reject_next_rpc = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Answer one request of the mock transport."""
        if request.method == "GET":
            return (
                httpx.Response(200, json=a2a_server.agent_card())
                if request.url.path.endswith("agent-card.json")
                else httpx.Response(404)
            )
        payload = json.loads(request.content)
        if request.url.path == "/api/a2a/token":
            if payload["client_secret"] != self.secret:
                return httpx.Response(401, json={"detail": "invalid pairing secret"})
            self.exchanges += 1
            token = f"jat_token{self.exchanges}"
            self.valid.add(token)
            return httpx.Response(200, json={"access_token": token, "token_type": "Bearer", "expires_in": 3600})
        auth = request.headers.get("authorization")
        self.rpc_auth.append(auth)
        if self.reject_next_rpc or auth is None or auth.removeprefix("Bearer ") not in self.valid:
            self.reject_next_rpc = False
            return httpx.Response(401)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": payload["id"],
                "result": {"message": {"role": "ROLE_AGENT", "parts": [{"text": "pong"}]}},
            },
        )


@pytest.fixture
def janus(monkeypatch):
    """Route the A2A client to a fake Janus peer and treat its host as public."""
    fake = FakeJanus()
    monkeypatch.setattr(mcp_service, "_resolved_addresses", lambda *_args: ["93.184.216.34"])
    monkeypatch.setattr(a2a_server, "rpc_url", lambda: f"{BASE}/api/a2a/rpc")
    monkeypatch.setattr(
        a2a_client, "_client", lambda: httpx.Client(transport=httpx.MockTransport(fake), follow_redirects=False)
    )
    return fake


def _paired_agent(db, user, secret="jpair_secret"):
    service = a2a_service.A2AService(db)
    agent = service.create_agent(user, name="Hosted", base_url=BASE, pairing_secret=secret)
    service.update_agent(agent, {"enabled": True})
    db.commit()
    return service, agent


def test_paired_agent_exchanges_once_and_reuses_the_token_until_it_nears_expiry(db, janus):
    """The cached token is reused; a token near its end is replaced before it is sent."""
    service, agent = _paired_agent(db, _user(db, "client-user"))
    assert service.ask(agent, "ping").text == "pong"
    assert service.ask(agent, "ping").text == "pong"
    assert janus.exchanges == 1 and janus.rpc_auth == ["Bearer jat_token1"] * 2
    agent.access_token_expires_at = agent.access_token_expires_at - timedelta(seconds=3560)  # ends in < 60 s
    db.commit()
    service.ask(agent, "ping")
    assert janus.exchanges == 2 and janus.rpc_auth[-1] == "Bearer jat_token2"


def test_a_revoked_token_is_replaced_once_and_the_question_retried(db, janus):
    """If the remote rejects the cached token, Janus exchanges again and retries a single time."""
    service, agent = _paired_agent(db, _user(db, "client-user"))
    service.ask(agent, "ping")
    janus.reject_next_rpc = True
    assert service.ask(agent, "ping").text == "pong"
    assert janus.exchanges == 2


def test_a_rotated_secret_is_reported_not_retried_forever(db, janus):
    """After the owner rotates the secret, asking fails with a clear message."""
    service, agent = _paired_agent(db, _user(db, "client-user"))
    janus.secret = "jpair_rotated"
    janus.valid.clear()
    with pytest.raises(a2a_client.A2AAuthError, match="pairing secret"):
        service.ask(agent, "ping")
    assert janus.exchanges == 1  # only the one at setup


def test_a_wrong_pairing_secret_shows_during_setup_and_can_be_replaced(db, janus):
    """Adding records the refusal and blocks the switch; a wrong replacement is refused, a right one works."""
    service = a2a_service.A2AService(db)
    agent = service.create_agent(_user(db, "client-user"), name="Hosted", base_url=BASE, pairing_secret="jpair_typo")
    db.commit()
    assert agent.rpc_url and "refused the pairing secret" in agent.last_error
    with pytest.raises(a2a_client.A2AAuthError):
        service.update_agent(agent, {"enabled": True})
    db.rollback()
    with pytest.raises(a2a_client.A2AAuthError):
        service.update_agent(agent, {"pairing_secret": "jpair_typo2"})
    db.rollback()
    service.update_agent(agent, {"pairing_secret": "jpair_secret"})
    assert agent.last_error is None
    service.update_agent(agent, {"enabled": True})
    db.commit()
    assert service.ask(agent, "ping").text == "pong"
    assert janus.exchanges == 1  # the token from the check is reused


def test_refreshing_after_a_rotation_switches_the_agent_off(db, janus):
    """Refresh tests the pairing too, not only the card."""
    service, agent = _paired_agent(db, _user(db, "client-user"))
    janus.secret = "jpair_rotated"
    service.refresh(agent)
    assert agent.enabled is False and "refused the pairing secret" in agent.last_error
    with pytest.raises(a2a_client.A2AAuthError):
        service.update_agent(agent, {"enabled": True})


@pytest.mark.parametrize("secret", ["jpair_secret", None])
def test_a_janus_without_a_public_base_url_is_noticed_during_setup(db, janus, monkeypatch, secret):
    """Its card names localhost: the asking side says which setting is missing and never calls its own machine."""
    monkeypatch.setattr(a2a_server, "rpc_url", lambda: "http://localhost:8080/api/a2a/rpc")
    monkeypatch.setattr(
        mcp_service,
        "_resolved_addresses",
        lambda host, _port: ["127.0.0.1" if host == "localhost" else "93.184.216.34"],
    )
    service = a2a_service.A2AService(db)
    agent = service.create_agent(_user(db, "client-user"), name="Hosted", base_url=BASE, pairing_secret=secret)
    assert f"set JANUS_BASE_URL to {BASE}" in agent.last_error
    with pytest.raises(a2a_client.A2AError, match="JANUS_BASE_URL"):
        service.update_agent(agent, {"enabled": True})
    assert janus.exchanges == 0


def test_an_explicit_default_port_is_the_same_origin(db, janus, monkeypatch):
    """``https://host:443`` and ``https://host`` are one origin."""
    monkeypatch.setattr(a2a_server, "rpc_url", lambda: f"{BASE}:443/api/a2a/rpc")
    service, agent = _paired_agent(db, _user(db, "client-user"))
    assert service.ask(agent, "ping").text == "pong"


def test_a_long_answer_reaches_the_peer_whole(db):
    """The run's JSON is stored uncut, so the peer reads the answer and not a truncated JSON object."""
    user = _user(db)
    peer = _peer(db, user).peer
    record = a2a_peer_runtime.start_task(db, peer, "List everything")
    answer = 'Line "one"\n' * 1500
    output = json.dumps({"has_context": True, "pointer": "", "answer": answer.strip()})
    factory = sessionmaker(bind=db.get_bind(), autocommit=False, autoflush=False)
    delegation_runtime.run_delegation(
        factory, record.id, task_executor=lambda *_args: AgentTaskRun(output=output, tool_calls=())
    )
    db.expire_all()
    question = a2a_peer_service.get_question(db, peer, record.delegation_id)
    assert (question.status, question.answer) == ("answered", answer.strip())


def test_pairing_secret_and_static_token_are_exclusive_and_never_returned(db, janus):
    """One credential kind at a time; the API says only that a pairing is configured."""
    user = _user(db, "client-user")
    service = a2a_service.A2AService(db)
    with pytest.raises(a2a_client.A2AError, match="not both"):
        service.create_agent(user, name="Both", base_url=BASE, token="t" * 40, pairing_secret="jpair_x")
    _, agent = _paired_agent(db, user)
    service.update_agent(agent, {"token": "static-token-value"})
    assert agent.encrypted_pairing_secret is None and agent.encrypted_access_token is None and agent.encrypted_token
    service.update_agent(agent, {"pairing_secret": "jpair_secret"})
    assert agent.encrypted_token is None and agent.encrypted_pairing_secret
    assert "jpair_secret" not in agent.encrypted_pairing_secret  # Fernet-encrypted at rest


def test_changing_the_base_url_drops_the_pairing(db, janus):
    """A pairing secret meant for one host never follows the URL to another."""
    service, agent = _paired_agent(db, _user(db, "client-user"))
    service.ask(agent, "ping")
    service.update_agent(agent, {"base_url": "https://other.example.com"})
    assert (agent.encrypted_pairing_secret, agent.encrypted_access_token, agent.access_token_expires_at) == (
        None,
        None,
        None,
    )


def test_a_card_pointing_to_another_origin_gets_no_pairing_credential(db, janus):
    """The pairing secret is only ever sent to the agent URL's own origin."""
    service, agent = _paired_agent(db, _user(db, "client-user"))
    agent.rpc_url = "https://elsewhere.example.com/rpc"
    with pytest.raises(a2a_client.A2AError, match="sends the saved token only"):
        service.ask(agent, "ping")
    assert janus.exchanges == 1 and janus.rpc_auth == []


def test_our_card_and_answers_are_understood_by_our_own_client(db, janus, monkeypatch):
    """Protocol round trip: the client parses the server's card and reads the task it polls."""
    user = _user(db, "round-trip")
    peer = _peer(db, user).peer
    monkeypatch.setattr(a2a_client, "POLL_INTERVAL_SECONDS", 0)
    card = a2a_client.fetch_card(BASE)
    assert card.protocol_version == "1.0" and card.rpc_url == f"{BASE}/api/a2a/rpc"

    polls = {"n": 0}

    def transport(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if payload["method"] == "GetTask":
            polls["n"] += 1
            if polls["n"] == 1:
                _complete(db, db.query(models.RuntimeDelegation).one())
        return httpx.Response(200, json=a2a_server.handle(db, peer, payload))

    monkeypatch.setattr(a2a_client, "_client", lambda: httpx.Client(transport=httpx.MockTransport(transport)))
    answer = a2a_client.A2AClient(card.rpc_url, card.protocol_version, token="unused").ask("What is the answer?")
    assert (answer.text, answer.state) == ("The answer is 42.", "completed")


# --- review findings: private context, id reuse, audit ordering ------------------------------


def _run_with_prompt(db, record) -> str:
    seen: list[str] = []

    def executor(_db, system_prompt, _tools, _objective):
        seen.append(system_prompt)
        return AgentTaskRun(output="Fine.", tool_calls=())

    factory = lambda: sessionmaker(bind=db.get_bind(), autocommit=False, autoflush=False)()  # noqa: E731
    delegation_runtime.run_delegation(factory, record.id, task_executor=executor)
    return seen[0]


def test_peer_tasks_do_not_carry_the_owners_private_context_in_their_prompt(db):
    """Pinned memory and the skill index stay out of a peer's prompt; a plain delegated task still has them."""
    user = _user(db)
    db.add(models.AgentMemoryFact(user_id=user.id, summary="Owner's secret garden gate code", pin="pinned"))
    db.add(models.AgentSkill(name="private-skill-name", description="private skill description", content="x"))
    db.commit()
    peer = _peer(db, user).peer
    _rpc(db, peer, "SendMessage", _message("What do you know?"))
    peer_prompt = _run_with_prompt(db, db.query(models.RuntimeDelegation).one())
    assert "garden gate code" not in peer_prompt and "private-skill-name" not in peer_prompt

    own = delegation_service.create_delegation(
        db,
        owner_id=user.id,
        parent_task_id="chat-task",
        objective="own",
        requested_tool_ids=(),
        allowed_tool_ids=["core"],
    )
    own_prompt = _run_with_prompt(db, own)
    assert "garden gate code" in own_prompt and "private-skill-name" in own_prompt  # the control: they do reach it


def test_a_replacement_peer_with_a_reused_id_cannot_read_the_old_peers_tasks(db):
    """SQLite reuses freed ids; unpairing must delete the tasks keyed to the old id."""
    user = _user(db)
    old = _peer(db, user, name="Old").peer
    task_id = _rpc(db, old, "SendMessage", _message("Q"))["result"]["task"]["id"]
    _complete(db, db.query(models.RuntimeDelegation).one())
    old_id = old.id
    a2a_peer_service.delete_peer(db, old)
    db.commit()
    assert db.query(models.RuntimeDelegation).count() == 0

    replacement = _peer(db, user, name="New").peer
    assert replacement.id == old_id  # the id really was reused
    assert _rpc(db, replacement, "GetTask", {"id": task_id})["error"]["code"] == a2a_server.TASK_NOT_FOUND


def test_deleting_a_user_also_deletes_the_tasks_their_peers_asked(db):
    """The user-deletion path forgets peer tasks too."""
    user = _user(db)
    _rpc(db, _peer(db, user).peer, "SendMessage", _message("Q"))
    a2a_peer_service.delete_all_for_user(db, user.id)
    db.commit()
    assert db.query(models.RuntimeDelegation).count() == 0


def test_audit_events_are_written_by_the_api_after_commit_not_inside_the_transaction(auth_client, db):
    """The service logs nothing while its transaction is open; the API logs once it has committed."""
    user = _user(db, "audit-user")
    created = a2a_peer_service.create_peer(
        db, user, name="Laptop", allowed_tool_ids=["core"], shareable=a2a_peer_runtime.shareable_tools()
    )
    a2a_peer_service.rotate_secret(db, created.peer)
    assert db.query(models.Event).filter(models.Event.source == "A2APeers").count() == 0
    db.rollback()

    paired = auth_client.post("/api/a2a/peers", json={"name": "Laptop", "allowed_tool_ids": ["core"]}).json()
    auth_client.post(f"/api/a2a/peers/{paired['peer']['id']}/rotate-secret")
    messages = {event.message for event in db.query(models.Event).filter(models.Event.source == "A2APeers")}
    assert {"a2a_peer.paired", "a2a_peer.rotated"} <= messages
