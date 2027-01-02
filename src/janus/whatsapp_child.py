"""The server's side of the WhatsApp connector process (``whatsapp_process``).

:class:`ConnectorProcess` starts one child per connection, sends it requests and says how it ended. A child
that dies, whatever the reason, never takes the server with it: the caller gets :class:`ConnectorLost`.
:func:`probe` asks a short-lived child whether Neonize loads at all, so the server never loads it itself.
"""

from __future__ import annotations

import json
import logging
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Sequence
from typing import Any

from janus import domain_changes, whatsapp_process

logger = logging.getLogger(__name__)

#: How long a request to the child may take, and how long a child gets to end after it was told to.
SEND_TIMEOUT_SECONDS = 30.0
STOP_TIMEOUT_SECONDS = 6.0
PROBE_TIMEOUT_SECONDS = 60.0

_COMMAND = (sys.executable, "-m", "janus.whatsapp_process")


class ConnectorLost(RuntimeError):
    """The connector process ended without being asked to."""


class ConnectorUnavailable(RuntimeError):
    """Neonize cannot be loaded on this host; starting the process again would not help."""


class NotConnected(RuntimeError):
    """There is no process, or it has no connection to WhatsApp right now."""


def describe_exit(code: int) -> str:
    """How a process ended, in words: ``killed by SIGSEGV`` or ``exit code 1``."""
    if code < 0:
        try:
            return f"killed by {signal.Signals(-code).name}"
        except ValueError:
            return f"killed by signal {-code}"
    return f"exit code {code}"


def probe(command: Sequence[str] = _COMMAND, timeout: float = PROBE_TIMEOUT_SECONDS) -> str | None:
    """Whether Neonize loads, tried in a child; the text for the owner when it does not."""
    try:
        done = subprocess.run(  # noqa: S603 - our own interpreter and module, no user input
            [*command, "--probe"], capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        return "WhatsApp is not supported on this host: the Neonize native library did not load in time."
    except OSError as exc:
        logger.warning("The WhatsApp connector process could not be started: %s", exc)
        return (
            "WhatsApp is not available: the connector process could not be started "
            f"({type(exc).__name__}). The server log has the details."
        )
    if done.returncode == whatsapp_process.EXIT_ENDED:
        return None
    for line in done.stdout.splitlines():
        message = _parse(line)
        if message.get("event") == "unavailable":
            return str(message.get("message"))
    return (
        "WhatsApp is not supported on this host: the Neonize native library crashed while loading "
        f"({describe_exit(done.returncode)}). Fix the host runtime and restart Janus."
    )


def _parse(line: str) -> dict[str, Any]:
    try:
        message = json.loads(line)
    except ValueError:
        return {}
    return message if isinstance(message, dict) else {}


class ConnectorProcess:
    """One connection to WhatsApp, held by a child process."""

    def __init__(
        self,
        *,
        session_database_path: str,
        client_uuid: str,
        account_id: int | None = None,
        setup_session_id: int | None = None,
        command: Sequence[str] = _COMMAND,
    ) -> None:
        """Describe the connection; nothing starts before :meth:`connect_and_run`."""
        if account_id is None and setup_session_id is None:
            raise ValueError("ConnectorProcess requires an account_id or a setup_session_id.")
        self.account_id = account_id
        self.setup_session_id = setup_session_id
        self._arguments = [*command, "--session-database", session_database_path, "--client-uuid", client_uuid]
        if account_id is not None:
            self._arguments += ["--account-id", str(account_id)]
        if setup_session_id is not None:
            self._arguments += ["--setup-session-id", str(setup_session_id)]
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._stopping = False
        self._next_id = 0
        self._waiting: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._last_event: dict[str, Any] = {}

    @property
    def pid(self) -> int | None:
        """The child's process id while it runs."""
        process = self._process
        return process.pid if process is not None and process.poll() is None else None

    def connect_and_run(self) -> None:
        """Blocking: start the child and read what it says until it ends.

        Returns when the connection ended by itself or was stopped. Raises :class:`ConnectorUnavailable` when
        Neonize cannot be loaded, and :class:`ConnectorLost` for every other end.
        """
        with self._lock:
            if self._stopping:
                return
            self._process = process = subprocess.Popen(  # noqa: S603 - our own interpreter and module
                self._arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
            )
        try:
            for line in process.stdout or ():
                self._take(_parse(line))
        finally:
            code = process.wait()
            self._release_waiting()
        if self._stopping or code == whatsapp_process.EXIT_ENDED:
            return
        detail = str(self._last_event.get("message") or "")
        if code == whatsapp_process.EXIT_UNAVAILABLE:
            raise ConnectorUnavailable(detail or "Neonize could not be loaded.")
        reason = f"{describe_exit(code)}: {detail}" if detail else describe_exit(code)
        raise ConnectorLost(f"its connector process stopped unexpectedly ({reason})")

    def _take(self, message: dict[str, Any]) -> None:
        if message.get("event") == "changed":
            # A commit in the child: tell the pages that are open, as a commit in the server would.
            owner, domains = message.get("owner"), message.get("domains")
            if isinstance(owner, int) and isinstance(domains, list):
                domain_changes.bus.publish({owner: {str(domain) for domain in domains}})
            return
        if "event" in message:
            self._last_event = message
            return
        with self._lock:
            waiting = self._waiting.pop(message.get("reply", -1), None)
        if waiting is not None:
            waiting[1].update(message)
            waiting[0].set()

    def _release_waiting(self) -> None:
        with self._lock:
            waiting, self._waiting = list(self._waiting.values()), {}
        for event, _answer in waiting:
            event.set()

    def _write(self, message: dict[str, Any]) -> bool:
        process = self._process
        if process is None or process.stdin is None or process.poll() is not None:
            return False
        try:
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
        except (OSError, ValueError):
            return False
        return True

    def send_text(self, chat_jid: str, text: str, timeout: float = SEND_TIMEOUT_SECONDS) -> tuple[str, float | None]:
        """Send a text; returns the provider's message id and its timestamp, as WhatsApp reported them."""
        arrived: threading.Event = threading.Event()
        answer: dict[str, Any] = {}
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
            self._waiting[request_id] = (arrived, answer)
            written = self._write({"op": "send", "id": request_id, "chat": chat_jid, "text": text})
        if not written:
            with self._lock:
                self._waiting.pop(request_id, None)
            raise NotConnected("the connector process is not running")
        if not arrived.wait(timeout):
            with self._lock:
                self._waiting.pop(request_id, None)
            raise TimeoutError("WhatsApp did not confirm the message in time; it may or may not have been sent")
        if not answer:
            raise NotConnected("the connector process ended before it confirmed the message")
        if not answer.get("ok"):
            if answer.get("connected") is False:
                raise NotConnected("no connection to WhatsApp")
            raise RuntimeError(str(answer.get("error") or "WhatsApp refused the message"))
        return str(answer.get("message_id") or ""), answer.get("timestamp")

    def stop(self, timeout: float = STOP_TIMEOUT_SECONDS) -> None:
        """End the child from any thread: ask first, then terminate, then kill."""
        with self._lock:
            self._stopping = True
            process = self._process
            self._write({"op": "stop"})
        if process is None:
            return
        for end in (None, process.terminate, process.kill):
            if end is not None:
                end()
            try:
                process.wait(timeout=timeout)
                return
            except subprocess.TimeoutExpired:
                continue


class PairingProcesses:
    """The short-lived connector processes of open pairing sessions, so they can be cancelled or replaced."""

    def __init__(self, on_lost: Callable[[int, str], None], factory: Callable[..., Any] = ConnectorProcess) -> None:
        """``on_lost(setup_session_id, reason)`` is told when a pairing process ends without being asked to."""
        self._lock = threading.Lock()
        self._processes: dict[int, Any] = {}
        self._on_lost = on_lost
        self._factory = factory

    def start(self, setup_session_id: int, session_database_path: str) -> None:
        """Start (or restart) the pairing process of one setup session."""
        self.stop(setup_session_id)
        process = self._factory(
            session_database_path=session_database_path,
            client_uuid=f"setup-{setup_session_id}",
            setup_session_id=setup_session_id,
        )
        with self._lock:
            self._processes[setup_session_id] = process

        def _run() -> None:
            try:
                process.connect_and_run()
            except (ConnectorLost, ConnectorUnavailable, OSError) as exc:
                logger.warning("Pairing process for setup session %s ended: %s", setup_session_id, exc)
                self._on_lost(setup_session_id, str(exc))
            finally:
                with self._lock:
                    if self._processes.get(setup_session_id) is process:
                        self._processes.pop(setup_session_id, None)

        threading.Thread(target=_run, daemon=True, name=f"whatsapp-pairing-{setup_session_id}").start()

    def stop(self, setup_session_id: int) -> None:
        """Stop and forget a pairing process, if one is running."""
        with self._lock:
            process = self._processes.pop(setup_session_id, None)
        if process is not None:
            process.stop()
