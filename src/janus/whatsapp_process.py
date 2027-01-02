"""The WhatsApp connector's own process: ``python -m janus.whatsapp_process``.

Neonize is a native library. A fault in it ends the process it runs in, so it runs here and not in the
server. ``whatsapp_child.ConnectorProcess`` starts this module once per connection and talks to it in
lines of JSON:

- the server writes ``{"op": "send", "id": 1, "chat": "...", "text": "..."}`` or ``{"op": "stop"}``;
  the end of the input (the server is gone) also stops the connection;
- this process writes ``{"event": "started"}``, ``{"event": "unavailable", "message": "..."}`` or
  ``{"event": "failed", "message": "..."}``, one ``{"reply": 1, "ok": true, ...}`` per request, and
  ``{"event": "changed", "owner": 1, "domains": ["whatsapp"]}`` after each commit, so that the server can tell
  open pages (``domain_changes`` is in-process and would not see a commit made here).

Everything else (messages, names, connection state, trigger events) goes into the database, as before.
``--probe`` only says whether Neonize loads at all. Exit codes: 0 ended, 1 failed, 3 Neonize cannot be loaded.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from typing import IO, Any

EXIT_ENDED = 0
EXIT_FAILED = 1
EXIT_UNAVAILABLE = 3

#: How long a stopped connection may take to end by itself before the process ends it.
_STOP_GRACE_SECONDS = 3.0


def load_error() -> str | None:
    """Try to load Neonize in this process; the text for the owner when it cannot be loaded."""
    try:
        __import__("neonize")
    except ModuleNotFoundError as exc:
        return (
            f"WhatsApp support is not installed: {exc}. "
            "Install the optional 'whatsapp' extra (`uv sync --extra whatsapp`) and restart Janus."
        )
    except (ImportError, OSError) as exc:  # the native library refuses this host, e.g. a glibc that is too old
        return (
            "WhatsApp is not supported on this host: the Neonize native library could not be loaded "
            f"({exc}). Fix the host runtime and restart Janus."
        )
    return None


class Channel:
    """The line to the server. Standard output itself is handed to the log, as the native library prints there."""

    def __init__(self, stream: IO[str] | None = None) -> None:
        """Take standard output for the protocol, or ``stream`` in a test."""
        self._lock = threading.Lock()
        if stream is not None:
            self._stream = stream
            return
        sys.stdout.flush()
        self._stream = os.fdopen(os.dup(1), "w", encoding="utf-8")
        os.dup2(2, 1)

    def send(self, **message: Any) -> None:
        """Write one message; a server that is gone is not an error here."""
        with self._lock:
            try:
                self._stream.write(json.dumps(message) + "\n")
                self._stream.flush()
            except (OSError, ValueError):
                pass


class ForwardedChanges:
    """Stands in for the server's change bus in this process: what a commit changed goes to the server."""

    def __init__(self, channel: Channel) -> None:
        """Forward over ``channel``."""
        self._channel = channel

    def has_subscribers(self) -> bool:
        """Always: whether a page is open is known to the server only."""
        return True

    def publish(self, changes: dict[Any, set[str]]) -> None:
        """Send one line per owner; rows without an owner do not occur here."""
        for owner, domains in changes.items():
            if isinstance(owner, int) and domains:
                self._channel.send(event="changed", owner=owner, domains=sorted(domains))


def send_text(connector: Any, chat: str, text: str) -> dict[str, Any]:
    """Send one text over the connector's client; the answer for the server."""
    client = getattr(connector, "client", None)
    if client is None:
        return {"ok": False, "connected": False, "error": "not connected"}
    try:
        response = client.send_message(chat, text)
    except Exception as exc:  # whatever the library raises goes to the caller in the server as text
        return {"ok": False, "connected": True, "error": f"{type(exc).__name__}: {exc}"}
    timestamp = getattr(response, "Timestamp", None)
    return {
        "ok": True,
        "message_id": str(getattr(response, "ID", "") or ""),
        "timestamp": timestamp if isinstance(timestamp, int | float) else None,
    }


def serve(connector: Any, channel: Channel, requests: IO[str], end: Any = os._exit) -> None:
    """Answer the server's requests until it says stop or goes away, then end the connection and the process."""
    for line in requests:
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if not isinstance(request, dict):
            continue
        if request.get("op") == "stop":
            break
        if request.get("op") == "send":
            reply = send_text(connector, str(request.get("chat", "")), str(request.get("text", "")))
            channel.send(reply=request.get("id"), **reply)
    # In Neonize, disconnect() can leave connect() blocking. The process ends either way.
    timer = threading.Timer(_STOP_GRACE_SECONDS, end, args=(EXIT_ENDED,))
    timer.daemon = True
    timer.start()
    connector.stop()


def run(args: argparse.Namespace, channel: Channel, requests: IO[str]) -> int:
    """Hold one connection until it ends."""
    message = load_error()
    if message is not None:
        channel.send(event="unavailable", message=message)
        return EXIT_UNAVAILABLE
    from janus import domain_changes, whatsapp_neonize

    whatsapp_neonize.loaded_in_this_process()
    domain_changes.bus = ForwardedChanges(channel)  # type: ignore[assignment]
    domain_changes.install()
    connector = whatsapp_neonize.NeonizeConnector(
        session_database_path=args.session_database,
        client_uuid=args.client_uuid,
        account_id=args.account_id,
        setup_session_id=args.setup_session_id,
    )
    threading.Thread(target=serve, args=(connector, channel, requests), daemon=True, name="whatsapp-requests").start()
    channel.send(event="started", pid=os.getpid())
    try:
        connector.connect_and_run()
    except Exception as exc:  # the edge of this process: say why, then end with a failure
        channel.send(event="failed", message=f"{type(exc).__name__}: {exc}")
        return EXIT_FAILED
    return EXIT_ENDED


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="janus.whatsapp_process", description=__doc__.splitlines()[0])
    parser.add_argument("--probe", action="store_true", help="only say whether Neonize can be loaded")
    parser.add_argument("--session-database")
    parser.add_argument("--client-uuid")
    parser.add_argument("--account-id", type=int)
    parser.add_argument("--setup-session-id", type=int)
    args = parser.parse_args(argv)
    if not args.probe:
        if not (args.session_database and args.client_uuid):
            parser.error("--session-database and --client-uuid are required")
        if args.account_id is None and args.setup_session_id is None:
            parser.error("give --account-id or --setup-session-id")
    return args


def main(argv: list[str] | None = None) -> int:
    """Entry point of the connector process."""
    args = _arguments(argv)
    channel = Channel()
    if args.probe:
        message = load_error()
        if message is not None:
            channel.send(event="unavailable", message=message)
            return EXIT_UNAVAILABLE
        return EXIT_ENDED
    return run(args, channel, sys.stdin)


if __name__ == "__main__":
    # A connection that ended may leave native threads behind; they must not keep the process alive.
    sys.stdout.flush()
    os._exit(main())
