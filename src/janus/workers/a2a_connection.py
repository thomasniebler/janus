"""Holds the connection to a paired Janus, so that it can ask this instance although nobody can call it.

One supervised thread per remote agent that may ask (``a2a_connection_service.set_inbound``) long-polls that
Janus: each request reports what changed about earlier questions and brings back new ones. A question becomes an
ordinary peer question here, so sharing, answer tiers, approval and the daily limit apply unchanged. Everything
needed after a restart is in the database.
"""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from janus import a2a_peer_runtime, a2a_server, database, event_logger, models, time_utils
from janus.services import a2a_client, a2a_connection_service, a2a_peer_service
from janus.services.a2a_connection_service import Update
from janus.services.a2a_service import A2AService
from janus.worker_manager import worker_manager

#: While a question is being worked on, look for its answer this often instead of holding a long poll.
WORKING_HOLD_SECONDS = 2
MIN_HOLD_SECONDS = 5
#: Pause after a poll that came back at once with nothing, and after one that could not start its question.
IDLE_PAUSE_SECONDS = 2.0
BUSY_PAUSE_SECONDS = 5.0
MAX_BACKOFF_SECONDS = 60
#: A refused secret or an instance without this feature needs a person; ask again rarely.
SLOW_BACKOFF_SECONDS = 300
_PAUSE_SLICE_SECONDS = 2.0

logger = logging.getLogger(__name__)


@dataclass
class Link:
    """What one worker remembers between polls; losing it costs nothing but a repeated question."""

    agent_id: int
    hold: int = a2a_connection_service.MAX_HOLD_SECONDS
    failures: int = 0
    #: Whether the last poll worked. The first one is not held, so the settings show at once that it does.
    established: bool = False
    #: Answers to questions that were refused before a record existed.
    refused: list[Update] = field(default_factory=list)


def _label(agent_id: int) -> str:
    return f"a2a-connection:{agent_id}"


def _load(db: Any, agent_id: int) -> tuple[models.A2AAgent, models.A2APeer] | None:
    agent = db.get(models.A2AAgent, agent_id)
    peer = a2a_connection_service.inbound_peer(db, agent) if agent is not None else None
    return (agent, peer) if agent is not None and peer is not None and peer.enabled else None


def _accept(db: Any, peer: models.A2APeer, item: Any) -> tuple[Update | None, bool]:
    """Start one collected question. Returns a refusal to report, and whether to try the question again later."""
    question_id = item.get("id") if isinstance(item, dict) else None
    text = item.get("question") if isinstance(item, dict) else None
    if not isinstance(question_id, str) or not 0 < len(question_id) <= 64:
        return None, False
    known = a2a_connection_service.known_question(db, peer, question_id)
    if known is not None:  # the last report did not arrive: send it again
        known.remote_state = None
        db.commit()
        return None, False
    if not isinstance(text, str) or not 0 < len(text.strip()) <= a2a_peer_service.MAX_QUESTION_CHARS:
        return Update(question_id, "rejected", "the question was refused"), False
    try:
        a2a_peer_runtime.start_task(db, peer, text.strip(), remote_id=question_id)
    except a2a_peer_service.PeerError as exc:
        db.rollback()
        if exc.reason == "busy":
            return None, True
        return Update(question_id, "rejected", a2a_server.REFUSALS.get(exc.reason, "the question was refused")), False
    return None, False


def _hold(link: Link, working: bool) -> int:
    if not link.established:
        return 0
    return min(link.hold, WORKING_HOLD_SECONDS) if working else link.hold


def poll_once(link: Link) -> bool:
    """Report and collect once. Returns ``False`` when the connection is no longer wanted."""
    with database.SessionLocal() as db:
        loaded = _load(db, link.agent_id)
        if loaded is None:
            return False
        agent, peer = loaded
        address = agent.base_url
        reports, working = a2a_connection_service.updates_to_report(db, peer)
        if agent.base_url != address or not peer.enabled:  # moved while the reports were gathered: not for the new host
            return True
        refused = link.refused[: a2a_connection_service.BATCH - len(reports)]
        body = {
            "updates": [asdict(update) for update in [*reports, *refused]],
            "wait_seconds": _hold(link, working),
        }
        started = time.monotonic()
        questions = A2AService(db).poll_connection(agent, body)
        took = time.monotonic() - started

        db.expire_all()
        loaded = _load(db, link.agent_id)  # the owner may have switched it off during the request
        if loaded is None:
            db.rollback()
            return False
        agent, peer = loaded
        if agent.base_url != address:  # what the old host asked does not count under the new host's permission
            db.rollback()
            link.refused.clear()
            return True
        a2a_connection_service.mark_reported(db, peer, reports)
        link.refused = [update for update in link.refused if update not in refused]
        agent.connection_seen_at = time_utils.utcnow().replace(tzinfo=None)
        agent.connection_error = None
        db.commit()
        busy = False
        for item in questions[: a2a_connection_service.BATCH]:
            refusal, later = _accept(db, peer, item)
            busy = busy or later
            if refusal is not None:
                link.refused.append(refusal)
    probing, link.established = not link.established, True
    if busy:
        time.sleep(BUSY_PAUSE_SECONDS)
    elif not questions and not probing and took < 1:
        time.sleep(IDLE_PAUSE_SECONDS)  # nothing was held (another poll took over, or a restart): do not spin
    return True


def _record_failure(agent_id: int, message: str) -> None:
    with database.SessionLocal() as db:
        loaded = _load(db, agent_id)
        if loaded is not None:
            loaded[0].connection_error = message[:500]
            db.commit()


def _pause(agent_id: int, seconds: float) -> None:
    """Wait before the next try; a change in the settings clears the error and ends the pause."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        time.sleep(min(_PAUSE_SLICE_SECONDS, seconds))
        with database.SessionLocal() as db:
            loaded = _load(db, agent_id)
            if loaded is None or loaded[0].connection_error is None:
                return


def _backoff(link: Link, exc: Exception, took: float) -> float:
    """Seconds to wait after a failed poll; a proxy that cuts held requests short gets shorter ones."""
    if isinstance(exc, a2a_client.A2AAuthError | a2a_client.A2ANotFoundError):
        return SLOW_BACKOFF_SECONDS
    if took > MIN_HOLD_SECONDS / 2:
        link.hold = max(MIN_HOLD_SECONDS, link.hold // 2)
    link.failures += 1
    return float(min(MAX_BACKOFF_SECONDS, 2**link.failures))


def connection_worker(agent_id: int) -> None:
    """Keep the connection until the owner ends it; that is no crash, so the supervisor must not restart it."""
    _keep_connection(agent_id)
    worker_manager.stop(_label(agent_id))


def _keep_connection(agent_id: int) -> None:
    link = Link(agent_id)
    with database.SessionLocal() as db:
        loaded = _load(db, agent_id)
        if loaded is None:
            return
        owner_id = loaded[0].user_id
    with event_logger.owned_by(owner_id):
        while True:
            started = time.monotonic()
            try:
                if not poll_once(link):
                    return
                link.failures = 0
            except Exception as exc:  # noqa: BLE001 - any failure is shown in the settings and retried
                if not isinstance(exc, a2a_client.A2AError):
                    logger.exception("The connection to a paired Janus failed")
                link.established = False
                pause = _backoff(link, exc, time.monotonic() - started)
                known = isinstance(exc, a2a_client.A2AError)
                _record_failure(agent_id, str(exc) if known else f"internal error ({exc.__class__.__name__})")
                _pause(agent_id, pause)
            worker_manager.heartbeat(_label(agent_id))


def start_connection_worker(agent_id: int) -> None:
    """Make sure a worker holds the connection; a running one reads the settings again on every poll."""
    if not worker_manager.status().get(_label(agent_id), {}).get("alive"):
        worker_manager.start(_label(agent_id), connection_worker, args=(agent_id,))


def start_all_connection_workers() -> None:
    """Hold every wanted connection that has no worker (at startup, and on each scheduler tick)."""
    with database.SessionLocal() as db:
        agent_ids = a2a_connection_service.connecting_agent_ids(db)
    for agent_id in agent_ids:
        start_connection_worker(agent_id)


__all__ = ["Link", "connection_worker", "poll_once", "start_all_connection_workers", "start_connection_worker"]
