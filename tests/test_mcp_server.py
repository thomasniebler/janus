"""Janus as an MCP server: both protocol eras on one endpoint, the three read-only tools, who gets in."""

import base64
from datetime import datetime

import pytest

from janus import models, planner_service  # noqa: F401 - planner_service first: the planner's import cycle
from janus.services import mcp_server
from janus.services.device_token_service import DeviceTokenService
from janus.services.local_planner_service import LocalPlannerService
from janus.services.memory_service import MemoryService

MODERN = "2026-07-28"


def _person(db, name: str) -> models.User:
    user = models.User(username=name, hashed_password="x")
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def owner(db):
    """A user who never signed in: only the token speaks for them."""
    mcp_server._recent.clear()
    user = _person(db, "owner")
    LocalPlannerService(db).create_task(user.id, {"title": "Renew the passport", "due_at": datetime(2027, 3, 1, 12)})
    MemoryService(db).create_fact(user_id=user.id, summary="Prefers trains to planes", user_stated=True)
    return user


@pytest.fixture
def token(db, owner) -> str:
    """The plaintext of the owner's ``mcp`` device token."""
    return DeviceTokenService(db).create_token(owner.id, "desk client", "mcp")[1]


def _legacy(client, token, method, params=None, *, message_id=1, version=None):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
    if version:
        headers["MCP-Protocol-Version"] = version
    body = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if message_id is not None:
        body["id"] = message_id
    return client.post("/api/mcp", json=body, headers=headers)


def _modern(client, token, method, params=None, *, headers=None, version=MODERN, drop=()):
    meta = {
        "io.modelcontextprotocol/protocolVersion": version,
        "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1"},
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    params = {**(params or {}), "_meta": meta}
    sent = {"Authorization": f"Bearer {token}", "MCP-Protocol-Version": version, "Mcp-Method": method}
    if method == "tools/call":
        sent["Mcp-Name"] = params["name"]
    sent.update(headers or {})
    for name in drop:
        sent.pop(name)
    return client.post(
        "/api/mcp", json={"jsonrpc": "2.0", "id": "r1", "method": method, "params": params}, headers=sent
    )


def _text(response) -> str:
    return response.json()["result"]["content"][0]["text"]


def test_a_client_of_the_handshake_era_initializes_lists_and_calls(client, token):
    """Revisions up to 2025-11-25: initialize, the initialized notification, then plain requests."""
    hello = _legacy(client, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
    assert hello.status_code == 200
    assert hello.json()["result"]["protocolVersion"] == "2025-06-18"
    assert hello.json()["result"]["capabilities"] == {"tools": {}}
    assert hello.json()["result"]["serverInfo"]["name"] == "Janus"
    assert "mcp-session-id" not in hello.headers

    ready = _legacy(client, token, "notifications/initialized", message_id=None, version="2025-06-18")
    assert (ready.status_code, ready.content) == (202, b"")

    listed = _legacy(client, token, "tools/list", version="2025-06-18").json()["result"]
    assert [tool["name"] for tool in listed["tools"]] == ["list_tasks", "search_memory", "search"]
    assert all(tool["annotations"]["readOnlyHint"] is True for tool in listed["tools"])
    assert "resultType" not in listed

    called = _legacy(client, token, "tools/call", {"name": "list_tasks", "arguments": {}}, version="2025-06-18")
    assert called.json()["result"]["isError"] is False
    assert _text(called) == "- [Todo] Renew the passport, due 2027-03-01"
    assert _legacy(client, token, "ping").json() == {"jsonrpc": "2.0", "id": 1, "result": {}}


def test_an_unknown_handshake_version_is_answered_with_the_newest_one_of_that_era(client, token):
    """The client then decides whether it can speak it."""
    hello = _legacy(client, token, "initialize", {"protocolVersion": "2024-11-05"})

    assert hello.json()["result"]["protocolVersion"] == "2025-11-25"


def test_a_client_of_the_stateless_era_needs_no_handshake(client, token):
    """Revision 2026-07-28: every request carries its version; results say that they are complete."""
    found = _modern(client, token, "server/discover")
    assert found.status_code == 200
    result = found.json()["result"]
    assert result["resultType"] == "complete"
    assert result["supportedVersions"] == ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26"]
    assert result["capabilities"] == {"tools": {}}
    assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "Janus"
    assert (result["ttlMs"], result["cacheScope"]) == (3_600_000, "public")

    listed = _modern(client, token, "tools/list").json()["result"]
    assert (listed["resultType"], len(listed["tools"])) == ("complete", 3)
    assert (listed["ttlMs"], listed["cacheScope"]) == (3_600_000, "public")

    called = _modern(client, token, "tools/call", {"name": "search_memory", "arguments": {"query": "trains"}})
    assert called.json()["id"] == "r1"
    assert called.json()["result"]["resultType"] == "complete"
    assert "ttlMs" not in called.json()["result"]  # a tool's answer is the caller's data and is never cached
    assert _text(called) == "- Prefers trains to planes"


def test_headers_that_disagree_with_the_body_are_refused(client, token):
    """A proxy routing on the header must never see another request than the server runs."""
    call = {"name": "list_tasks", "arguments": {}}
    cases = [
        _modern(client, token, "tools/list", drop=("Mcp-Method",)),
        _modern(client, token, "tools/list", headers={"Mcp-Method": "tools/call"}),
        _modern(client, token, "tools/call", call, drop=("Mcp-Name",)),
        _modern(client, token, "tools/call", call, headers={"Mcp-Name": "search"}),
        _modern(client, token, "tools/call", call, headers={"Mcp-Name": "=?base64?not base64?="}),
        _modern(client, token, "tools/list", drop=("MCP-Protocol-Version",)),
    ]

    for refused in cases:
        assert (refused.status_code, refused.json()["error"]["code"]) == (400, -32020)

    encoded = "=?base64?" + base64.b64encode(b"list_tasks").decode() + "?="
    assert _modern(client, token, "tools/call", call, headers={"Mcp-Name": encoded}).status_code == 200


def test_an_unsupported_version_is_answered_with_the_supported_ones(client, token):
    """The client retries with one of them instead of falling back to the handshake."""
    refused = _modern(client, token, "tools/list", version="1900-01-01")

    assert refused.status_code == 400
    assert refused.json()["error"] == {
        "code": -32022,
        "message": "Unsupported protocol version",
        "data": {"supported": ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26"], "requested": "1900-01-01"},
    }


def test_unknown_methods_and_tools_are_protocol_errors(client, token):
    """404 in the stateless era, where the status tells a modern server from an old one; else in the body."""
    modern = _modern(client, token, "resources/list")
    legacy = _legacy(client, token, "resources/list")
    handshake = _modern(client, token, "initialize")
    tool = _legacy(client, token, "tools/call", {"name": "delete_everything", "arguments": {}})

    assert (modern.status_code, modern.json()["error"]["code"]) == (404, -32601)
    assert (legacy.status_code, legacy.json()["error"]["code"]) == (200, -32601)
    assert (handshake.status_code, handshake.json()["error"]["code"]) == (404, -32601)
    assert tool.json()["error"] == {"code": -32602, "message": "Unknown tool: delete_everything"}


def test_arguments_a_model_got_wrong_come_back_as_a_tool_error_it_can_read(client, token):
    """Not a protocol error: the calling model can correct itself."""
    for arguments, said in (
        ({"limit": 0}, "limit must be a whole number of at least 1"),
        ({"limit": "ten"}, "limit must be a whole number of at least 1"),
        ({"include_done": "yes"}, "include_done must be true or false"),
        ({"everything": True}, "unknown arguments: everything"),
    ):
        answered = _legacy(client, token, "tools/call", {"name": "list_tasks", "arguments": arguments})
        assert answered.json()["result"] == {"content": [{"type": "text", "text": said}], "isError": True}

    no_query = _legacy(client, token, "tools/call", {"name": "search", "arguments": {}})
    assert no_query.json()["result"]["isError"] is True


def test_the_tools_answer_only_from_the_token_owners_data(client, db, owner, token):
    """Another user's tasks, facts and hits never appear."""
    other = _person(db, "other")
    LocalPlannerService(db).create_task(other.id, {"title": "Renew the lease"})
    MemoryService(db).create_fact(user_id=other.id, summary="Prefers planes", user_stated=True)

    def call(name, **arguments):
        return _text(_legacy(client, token, "tools/call", {"name": name, "arguments": arguments}))

    assert "lease" not in call("list_tasks", include_done=True)
    assert call("search_memory") == "- Prefers trains to planes"
    assert call("search_memory", query="planes") == "- Prefers trains to planes"
    assert call("search_memory", query="zeppelin") == "Nothing remembered for that."
    found = call("search", query="renew")
    assert "[tasks] Renew the passport" in found
    assert "lease" not in found
    assert call("search", query="zeppelin") == "Nothing found."


def test_reading_from_outside_does_not_count_as_janus_using_a_fact(client, db, owner, token):
    """Fact ageing counts Janus's own reads; an outside client must not keep a stale fact looking fresh."""
    before = db.query(models.AgentMemoryFact).one().last_accessed_at

    _legacy(client, token, "tools/call", {"name": "search_memory", "arguments": {}})

    db.expire_all()
    assert db.query(models.AgentMemoryFact).one().last_accessed_at == before


def test_only_an_mcp_token_gets_in(client, db, owner, token):
    """No token, a token of another scope, a revoked token and a web session are all refused."""
    service = DeviceTokenService(db)
    inbox = service.create_token(owner.id, "popup", "inbox")[1]
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}

    nobody = client.post("/api/mcp", json=body)
    assert nobody.status_code == 401
    assert nobody.headers["www-authenticate"] == "Bearer"
    assert client.post("/api/mcp", json=body, headers={"Authorization": f"Bearer {inbox}"}).status_code == 401
    assert client.get("/api/inbox", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    record = next(row for row in service.list_tokens(owner.id) if row.scope == "mcp")
    service.revoke_token(owner.id, record.id)
    assert _legacy(client, token, "tools/list").status_code == 401


def test_a_page_of_another_origin_is_refused_whatever_token_it_holds(client, token):
    """DNS rebinding: the browser names the page's origin, and only Janus's own pass."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    auth = {"Authorization": f"Bearer {token}"}

    foreign = client.post("/api/mcp", json=body, headers={**auth, "Origin": "https://evil.example"})
    own = client.post("/api/mcp", json=body, headers={**auth, "Origin": "http://testserver"})

    assert foreign.status_code == 403
    assert own.status_code == 200


def test_there_is_no_stream_and_no_batch(client, token):
    """GET and DELETE belong to the old stream and session; several messages in one POST are not taken."""
    auth = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/mcp", headers=auth).status_code == 405
    assert client.delete("/api/mcp", headers=auth).status_code == 405
    batch = client.post("/api/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}], headers=auth)
    assert (batch.status_code, batch.json()["error"]["code"]) == (400, -32600)
    odd = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping", "params": []}, headers=auth)
    assert (odd.status_code, odd.json()["error"]["code"]) == (400, -32602)


def test_tool_calls_are_limited_per_minute(client, token, monkeypatch):
    """A leaked token cannot page through everything at full speed."""
    monkeypatch.setattr(mcp_server, "MAX_CALLS_PER_MINUTE", 2)
    call = {"name": "list_tasks", "arguments": {}}

    answers = [_legacy(client, token, "tools/call", call) for _ in range(3)]

    assert [answer.status_code for answer in answers] == [200, 200, 429]
    assert answers[2].json()["error"]["code"] == -32000
    assert _legacy(client, token, "tools/list").status_code == 200
