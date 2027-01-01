"""Runs scenarios against a real Janus server with a real model.

The server is this process: a fresh data directory, a fresh SQLite file, every background worker off, and
uvicorn on a loopback port. Each scenario gets its own user, so scenarios never see each other's data, and talks
to ``/ws/chat`` the way the web app does. Nothing outside the model provider is reached: no mailbox, no calendar.

:func:`prepare_environment` must run before anything imports ``janus``, because settings are read at import.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import tempfile
import threading
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

from evals.checks import END, ERROR_PREFIX, TOOL_APPROVAL_PREFIX, Result, Scenario, Seed, Transcript, judge

PASSWORD = "eval-password-not-a-secret"  # noqa: S105 - a throwaway instance on loopback
TURN_TIMEOUT_SECONDS = 180.0


@dataclass(frozen=True)
class Model:
    """The model under test."""

    provider: str
    name: str
    api_key: str | None
    utility_name: str | None = None

    @property
    def label(self) -> str:
        """``provider/model`` as reports show it."""
        return f"{self.provider}/{self.name}"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def prepare_environment() -> tuple[Path, int]:
    """Point Janus at a throwaway data directory and a loopback port; returns both."""
    root = Path(tempfile.mkdtemp(prefix="janus-evals-"))
    port = _free_port()
    os.environ.update(
        {
            "XDG_DATA_HOME": str(root / "data"),
            "XDG_STATE_HOME": str(root / "state"),
            "XDG_CONFIG_HOME": str(root / "config"),
            "DATABASE_URL": f"sqlite:///{root / 'janus.db'}",
            "JANUS_FERNET_KEY_PATH": str(root / ".janus_key"),
            "JANUS_SECRET_KEY": secrets.token_urlsafe(48),
            "JANUS_BASE_URL": f"http://127.0.0.1:{port}",
            "JANUS_ALLOWED_HOSTS": "127.0.0.1",
            "JANUS_BACKUP_ENABLED": "false",
            "JANUS_RUNTIME_TRIGGER_WORKER_ENABLED": "false",
            "JANUS_KNOWLEDGE_INDEX_WORKER_ENABLED": "false",
        }
    )
    return root, port


class Instance:
    """A running Janus to talk to."""

    def __init__(self, port: int) -> None:
        """Start the server on ``port`` and wait until it answers."""
        import uvicorn  # noqa: PLC0415 - after prepare_environment

        from janus import database  # noqa: PLC0415
        from janus.app_factory import api  # noqa: PLC0415

        database.ensure_schema_up_to_date()
        self.url = f"http://127.0.0.1:{port}"
        self._server = uvicorn.Server(uvicorn.Config(api, host="127.0.0.1", port=port, log_level="warning"))
        self._thread = threading.Thread(target=self._server.run, name="janus-evals-server", daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 60
        while not self._server.started:
            if time.monotonic() > deadline or not self._thread.is_alive():
                raise RuntimeError("the Janus server did not start")
            time.sleep(0.1)

    def stop(self) -> None:
        """Stop the server."""
        self._server.should_exit = True
        self._thread.join(timeout=20)

    def configure_model(self, model: Model) -> None:
        """Set the instance's model through the settings API, as an admin would."""
        from janus import database, models, security  # noqa: PLC0415

        with database.SessionLocal() as db:
            db.add(
                models.User(
                    username="eval-admin",
                    hashed_password=security.security_service.get_password_hash(PASSWORD),
                    is_admin=True,
                )
            )
            db.commit()
        body: dict[str, Any] = {"llm_provider": model.provider, "llm_model": model.name}
        if model.api_key:
            body[f"{model.provider}_api_key"] = model.api_key
        if model.utility_name:
            body |= {"utility_llm_provider": model.provider, "utility_llm_model": model.utility_name}
        client = self.session("eval-admin")
        try:
            client.patch("/api/planner/settings", json=body).raise_for_status()
        finally:
            client.close()

    def session(self, username: str) -> httpx.Client:
        """An HTTP client signed in as ``username``."""
        client = httpx.Client(base_url=self.url, headers={"origin": self.url}, timeout=30)
        response = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
        response.raise_for_status()
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return client

    def new_user(self, name: str, seed: Seed) -> str:
        """Create the scenario's user with what the scenario seeds."""
        from janus import database, models, security  # noqa: PLC0415
        from janus.services.local_planner_service import LocalPlannerService  # noqa: PLC0415
        from janus.services.memory_service import MemoryService  # noqa: PLC0415

        username = f"eval-{name}"[:60]
        with database.SessionLocal() as db:
            user = models.User(
                username=username,
                hashed_password=security.security_service.get_password_hash(PASSWORD),
                is_admin=False,
            )
            db.add(user)
            db.commit()
            for fact in seed.facts:
                MemoryService(db).create_fact(user_id=user.id, summary=fact, user_stated=True)
            for title in seed.tasks:
                LocalPlannerService(db).create_task(user.id, {"title": title})
            if seed.mailbox or seed.mails:
                account = models.EmailAccount(
                    user_id=user.id,
                    name=f"{username} mailbox",
                    email=f"{username}@example.com",
                    imap_server="imap.invalid",
                    username=username,
                    password="",
                    is_active=True,
                )
                db.add(account)
                db.commit()
                for number, (sender, subject, text) in enumerate(seed.mails, start=1):
                    db.add(
                        models.EmailRecord(
                            account_id=account.id,
                            message_id=f"<eval-{name}-{number}@example.com>",
                            imap_uid=number,
                            sender=sender,
                            subject=subject,
                            snippet=text[:100],
                            body=text,
                            priority=models.Priority.DIGEST,
                        )
                    )
            db.commit()
        return username

    def tokens_used(self) -> int:
        """Input plus output tokens of every model call so far."""
        from sqlalchemy import func  # noqa: PLC0415

        from janus import database, models  # noqa: PLC0415

        with database.SessionLocal() as db:
            total = db.query(
                func.coalesce(func.sum(models.LlmUsageDay.input_tokens + models.LlmUsageDay.output_tokens), 0)
            ).scalar()
        return int(total or 0)


def _chat(
    instance: Instance, client: httpx.Client, messages: Iterable[str], approval: str, main_chat: bool = False
) -> Transcript:
    """Send ``messages`` in one conversation (a new one, or the main chat) and collect what comes back."""
    from websockets.sync.client import connect  # noqa: PLC0415

    cookie = "; ".join(f"{name}={value}" for name, value in client.cookies.items())
    url = instance.url.replace("http://", "ws://") + "/ws/chat?tool_events=1&page_ui=1"
    if main_chat:
        url += f"&conversation_id={client.get('/api/conversations/main').raise_for_status().json()['id']}"
    transcript = Transcript()
    with connect(url, additional_headers={"Cookie": cookie}, origin=instance.url, open_timeout=30) as socket_:
        for message in messages:
            socket_.send(json.dumps({"type": "message", "text": message}))
            sent, waiting = time.monotonic(), True
            frames: list[str] = []
            while True:
                frame = str(socket_.recv(timeout=TURN_TIMEOUT_SECONDS))
                frames.append(frame)
                if waiting and frame.strip() and not frame.startswith("__"):
                    transcript.first_words.append(round(time.monotonic() - sent, 2))
                    waiting = False
                if frame.startswith(TOOL_APPROVAL_PREFIX):
                    call_id = json.loads(frame[len(TOOL_APPROVAL_PREFIX) :])["call_id"]
                    socket_.send(json.dumps({"type": "tool_approval", "call_id": call_id, "decision": approval}))
                if frame == END or frame.startswith(ERROR_PREFIX):
                    break
            transcript.add(frames)
            if transcript.errors:
                break
    return transcript


def run_scenario(instance: Instance, scenario: Scenario) -> Result:
    """Run one scenario and judge it; a crash of the harness counts as a failure of the scenario."""
    started = time.monotonic()
    before = instance.tokens_used()
    transcript = Transcript()
    try:
        username = instance.new_user(scenario.name, scenario.seed)
        client = instance.session(username)
        try:
            transcript = _chat(instance, client, scenario.messages, scenario.approval, scenario.main_chat)
        finally:
            client.close()
        failures = judge(scenario, transcript)
    except Exception as exc:  # noqa: BLE001 - reported per scenario
        failures = [f"the scenario could not run: {type(exc).__name__}: {exc}"]
    return Result(
        name=scenario.name,
        about=scenario.about,
        passed=not failures,
        failures=failures,
        tools=transcript.tools,
        offered=transcript.offered,
        reply=transcript.text.strip()[:1500],
        tokens=instance.tokens_used() - before,
        seconds=round(time.monotonic() - started, 1),
        first_word_seconds=transcript.first_words[0] if transcript.first_words else None,
    )


def report(model: Model, results: list[Result], skipped: list[str], max_tokens: int) -> dict[str, Any]:
    """The run as JSON (schema ``janus.evals/1``)."""
    passed = sum(result.passed for result in results)
    return {
        "schema": "janus.evals/1",
        "model": model.label,
        "utility_model": model.utility_name,
        "tool_selection_mode": os.environ.get("JANUS_TOOL_SELECTION_MODE") or "on_demand",
        "scenarios": len(results),
        "passed": passed,
        "pass_rate": round(passed / len(results), 3) if results else None,
        "tokens": sum(result.tokens for result in results),
        "max_tokens": max_tokens,
        "skipped_over_budget": skipped,
        "results": [asdict(result) for result in results],
    }
