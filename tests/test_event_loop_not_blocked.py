"""A request that waits for the database or hashes a password never holds up the others (#211)."""

import ast
import threading
from pathlib import Path

import httpx

from janus.services import auth_service

API = Path(__file__).resolve().parents[1] / "src" / "janus" / "api"


def test_other_requests_answer_while_a_login_waits(client, monkeypatch):
    """A login stuck in its database or password work runs on a worker thread, so the server still answers."""
    entered = threading.Event()
    release = threading.Event()
    released_in_time = []

    def stuck(self, username, password):
        entered.set()
        released_in_time.append(release.wait(20))
        return None

    monkeypatch.setattr(auth_service.AuthService, "authenticate_user", stuck)
    answers = []
    login = threading.Thread(
        target=lambda: answers.append(client.post("/api/auth/login", json={"username": "u", "password": "p" * 12}))
    )
    login.start()
    try:
        assert entered.wait(10)
        # Were the login on the event loop, this request would only be served after the 20 s above.
        # Sent past the client's own wait for an idle server, which the stuck login would never satisfy.
        headers = httpx.Headers({"host": "testserver", "connection": "close"})
        other = client._perform_socket_request("GET", "/api/status/health", headers, None)  # noqa: SLF001
        assert other.status_code == 200
    finally:
        release.set()
        login.join(30)

    assert released_in_time == [True]
    assert answers[0].status_code == 401


def test_no_route_takes_a_session_on_the_event_loop():
    """Every `async def` handler with a session is one of the four that only use it inside the thread pool."""
    found = set()
    for path in sorted(API.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.AsyncFunctionDef) and "get_db" in ast.unparse(node.args):
                found.add(f"{path.name}:{node.name}")

    assert found == {
        "a2a_peers.py:connect",
        "a2a_peers.py:rpc",
        "emails.py:test_account_connection",
        "webhooks.py:deliver",
    }
