"""Questions to a paired Janus that nobody can call from outside, carried by the connection it holds itself.

Two roles, each on its own instance:

* **The reachable instance** (:func:`receive`, :func:`waiting_questions`, :func:`ask`, :func:`check`). The paired
  peer polls ``POST /api/a2a/connect`` with its bearer token. Its first poll makes it a remote agent of the peer's
  owner (``A2AAgent.peer_id``), so chat can ask it like any other, with approval of every prompt. A question waits
  in ``a2a_connection_questions`` until the peer confirms it, for at most :data:`QUESTION_TTL`.
* **The instance that connects** (:func:`set_inbound`, :func:`updates_to_report`, :func:`mark_reported`). Its owner
  decides per remote agent whether that agent may ask, what it may read and what goes out without approval. That
  choice is an ``A2APeer`` with ``agent_id``, so the questions run, wait for approval, count and expire like those
  of any peer. ``workers/a2a_connection.py`` does the polling.

Delivery is at least once: a question is handed out again until the peer reports a state for it, and the peer
recognizes a question it already has by its id.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import Counter
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Query, Session

from janus import models
from janus.services import a2a_client, a2a_peer_questions, a2a_peer_service

#: As long as the asking side waits for a late answer (``a2a_pending_service.GIVE_UP_AFTER``).
QUESTION_TTL = timedelta(days=8)
#: Longest time one poll is held open; below the read timeout of common reverse proxies and of our own client.
MAX_HOLD_SECONDS = 20
#: A peer that has not polled for this long counts as disconnected (one held poll plus a slow retry).
CONNECTED_WITHIN = timedelta(seconds=60)
MAX_WAITING_PER_PEER = 20
BATCH = 5
QUEUED = "queued"
_FINAL = frozenset({"completed", "rejected", "failed"})
#: States a peer may report for a question.
REPORTED_STATES = _FINAL | {"working", a2a_client.AWAITING_APPROVAL_STATE}
_POLL_SECONDS = 0.5


@dataclass(frozen=True)
class Update:
    """The state of one question, as the answering instance reports it."""

    id: str
    state: str
    text: str = ""


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def is_connected(agent: models.A2AAgent, now: datetime | None = None) -> bool:
    """Whether the connection worked within the last minute."""
    seen = agent.connection_seen_at
    return seen is not None and agent.connection_error is None and (now or _now()) - seen < CONNECTED_WITHIN


# --- the reachable instance: hold polls, queue questions, take answers --------------------------------------


class Holds:
    """Wakes held polls: when a question arrives, when a newer poll of the same peer replaces one, at shutdown."""

    def __init__(self) -> None:
        """Start with no polls held."""
        self._lock = threading.Lock()
        self._questions: Counter[int] = Counter()
        self._polls: Counter[int] = Counter()
        self.stopping: Callable[[], bool] = lambda: False

    def notify(self, peer_id: int) -> None:
        """Tell the peer's held poll that a question waits."""
        with self._lock:
            self._questions[peer_id] += 1

    def begin(self, peer_id: int) -> int:
        """Register a new poll of the peer; an older one that is still held ends."""
        with self._lock:
            self._polls[peer_id] += 1
            return self._polls[peer_id]

    def seen(self, peer_id: int) -> int:
        """A marker that changes with every :meth:`notify`."""
        return self._questions[peer_id]

    def ended(self, peer_id: int, poll: int) -> bool:
        """Whether this poll should be answered now although nothing waits."""
        return self._polls[peer_id] != poll or self.stopping()


holds = Holds()


def _connected_agent(db: Session, peer: models.A2APeer) -> models.A2AAgent:
    """The remote agent that stands for the peer, created on its first poll and named like the peer."""
    agent = db.query(models.A2AAgent).filter(models.A2AAgent.peer_id == peer.id).first()
    if agent is None:
        agent = models.A2AAgent(user_id=peer.user_id, name=peer.name, base_url="", enabled=True, peer_id=peer.id)
        db.add(agent)
    return agent


def receive(db: Session, peer: models.A2APeer, updates: list[Update]) -> None:
    """Note that the peer is connected and store what it reports about its questions (the caller commits)."""
    now = _now()
    agent = _connected_agent(db, peer)
    agent.connection_seen_at = now
    db.flush()
    for update in updates[:BATCH]:
        row = (
            _questions_of(db, peer.id)
            .filter(
                models.A2AConnectionQuestion.question_id == update.id, models.A2AConnectionQuestion.expires_at > now
            )
            .first()
        )
        if row is None or row.state in _FINAL or update.state not in REPORTED_STATES:
            continue
        row.state = update.state
        row.text = update.text[: a2a_client.MAX_ANSWER_CHARS]
        if update.state in _FINAL:  # deliver a late answer on the next tick instead of the next scheduled check
            db.query(models.A2APendingAnswer).filter(
                models.A2APendingAnswer.agent_id == agent.id, models.A2APendingAnswer.remote_task_id == update.id
            ).update({"next_check_at": now}, synchronize_session=False)
    db.flush()


def _questions_of(db: Session, peer_id: int) -> Query[models.A2AConnectionQuestion]:
    return db.query(models.A2AConnectionQuestion).filter(models.A2AConnectionQuestion.peer_id == peer_id)


def waiting_questions(db: Session, peer_id: int) -> list[dict[str, str]]:
    """The peer's questions it has not confirmed yet, oldest first."""
    rows = (
        _questions_of(db, peer_id)
        .filter(models.A2AConnectionQuestion.state == QUEUED, models.A2AConnectionQuestion.expires_at > _now())
        .order_by(models.A2AConnectionQuestion.id)
        .limit(BATCH)
    )
    return [{"id": row.question_id, "question": row.question} for row in rows]


def _peer_of(db: Session, agent: models.A2AAgent) -> models.A2APeer:
    peer = db.get(models.A2APeer, agent.peer_id)
    if not agent.enabled or peer is None or not peer.enabled:
        raise a2a_client.A2AError("the agent is switched off")
    return peer


def _answer(agent: models.A2AAgent, row: models.A2AConnectionQuestion) -> a2a_client.AgentAnswer:
    state = row.state
    if state == QUEUED:
        state = "submitted" if is_connected(agent) else a2a_client.NOT_CONNECTED_STATE
    return a2a_client.AgentAnswer(text=row.text or "", state=state, task_id=row.question_id)


def ask(
    db: Session,
    agent: models.A2AAgent,
    prompt: str,
    *,
    deadline_seconds: float = a2a_client.TASK_DEADLINE_SECONDS,
) -> a2a_client.AgentAnswer:
    """Queue a question for the connected peer and wait a while for its answer; commits.

    Returns at once when the peer is not connected: the question then waits, and the answer comes later.
    """
    peer = _peer_of(db, agent)
    now = _now()
    _questions_of(db, peer.id).filter(models.A2AConnectionQuestion.expires_at < now - timedelta(days=1)).delete(
        synchronize_session=False
    )
    waiting = _questions_of(db, peer.id).filter(
        models.A2AConnectionQuestion.state == QUEUED, models.A2AConnectionQuestion.expires_at > now
    )
    if waiting.count() >= MAX_WAITING_PER_PEER:
        db.rollback()
        raise a2a_client.A2AError(f"{MAX_WAITING_PER_PEER} questions already wait for it to connect")
    row = models.A2AConnectionQuestion(
        user_id=agent.user_id,
        peer_id=peer.id,
        question_id=str(uuid.uuid4()),
        question=prompt,
        state=QUEUED,
        expires_at=now + QUESTION_TTL,
    )
    db.add(row)
    db.commit()
    holds.notify(peer.id)
    deadline = time.monotonic() + deadline_seconds
    while True:
        db.refresh(row)
        db.refresh(agent)
        answer = _answer(agent, row)
        db.commit()  # end the read transaction, so the next look sees what the peer reported meanwhile
        if answer.finished or answer.state in (a2a_client.AWAITING_APPROVAL_STATE, a2a_client.NOT_CONNECTED_STATE):
            return answer
        if time.monotonic() >= deadline:
            return answer
        time.sleep(_POLL_SECONDS)


def check(db: Session, agent: models.A2AAgent, question_id: str) -> a2a_client.AgentAnswer:
    """The current state of a question asked earlier."""
    peer = _peer_of(db, agent)
    row = _questions_of(db, peer.id).filter(models.A2AConnectionQuestion.question_id == question_id).first()
    if row is None:
        raise a2a_client.A2ATaskNotFoundError("the question is gone")
    return _answer(agent, row)


def forget_peer(db: Session, peer: models.A2APeer) -> None:
    """Drop the questions waiting for a peer that is being deleted, and the agent that stands for it."""
    from janus.services.a2a_service import A2AService  # lazy: that module imports this one

    _questions_of(db, peer.id).delete(synchronize_session=False)
    agent = db.query(models.A2AAgent).filter(models.A2AAgent.peer_id == peer.id).first()
    if agent is not None:
        A2AService(db).delete_agent(agent)


# --- the instance that connects: what the remote agent may ask, and what to report ---------------------------


def inbound_peer(db: Session, agent: models.A2AAgent) -> models.A2APeer | None:
    """The peer that stands for the agent's own questions, or ``None`` while it was never allowed to ask."""
    return db.query(models.A2APeer).filter(models.A2APeer.agent_id == agent.id).first()


def set_inbound(
    db: Session,
    user: models.User,
    agent: models.A2AAgent,
    *,
    enabled: bool,
    allowed_tool_ids: list[str],
    auto_tier: str,
    shareable: Collection[str],
) -> models.A2APeer:
    """Decide whether a paired agent may ask this instance, what it may read, and what goes out by itself."""
    if enabled and not agent.encrypted_pairing_secret:
        raise a2a_peer_service.PeerError("only another Janus added with a pairing secret can ask this one", 422)
    peer = inbound_peer(db, agent)
    if peer is None:
        peer = a2a_peer_service.create_peer(
            db,
            user,
            name=agent.name,
            allowed_tool_ids=allowed_tool_ids,
            shareable=shareable,
            auto_tier=auto_tier,
            agent_id=agent.id,
        ).peer
    a2a_peer_service.update_peer(
        db, peer, enabled=enabled, allowed_tool_ids=allowed_tool_ids, shareable=shareable, auto_tier=auto_tier
    )
    agent.connection_error = None
    if not enabled:
        agent.connection_seen_at = None
    db.flush()
    return peer


def follow_agent(db: Session, agent: models.A2AAgent, *, moved: bool) -> None:
    """Keep the inbound peer in step: it shares the agent's name, and permission does not follow to a new host."""
    peer = inbound_peer(db, agent)
    if peer is None:
        return
    peer.name = agent.name
    agent.connection_error = None  # a changed credential is worth another look
    if moved or not agent.encrypted_pairing_secret:
        peer.enabled = False
        agent.connection_seen_at = None
        # Answers meant for the old host must never be reported to the next one, whatever it is allowed later.
        db.query(models.A2APeerQuestion).filter(models.A2APeerQuestion.peer_id == peer.id).update(
            {"remote_id": None}, synchronize_session="fetch"
        )


def connecting_agent_ids(db: Session) -> list[int]:
    """The remote agents this instance holds a connection to."""
    rows = db.query(models.A2APeer.agent_id).filter(
        models.A2APeer.agent_id.is_not(None), models.A2APeer.enabled.is_(True)
    )
    return [row.agent_id for row in rows]


def known_question(db: Session, peer: models.A2APeer, question_id: str) -> models.A2APeerQuestion | None:
    """The local record of a question collected earlier."""
    return (
        db.query(models.A2APeerQuestion)
        .filter(models.A2APeerQuestion.peer_id == peer.id, models.A2APeerQuestion.remote_id == question_id)
        .first()
    )


def updates_to_report(db: Session, peer: models.A2APeer) -> tuple[list[Update], bool]:
    """What changed since the last report, and whether a question is still being worked on (commits)."""
    rows = (
        db.query(models.A2APeerQuestion.delegation_id)
        .filter(
            models.A2APeerQuestion.peer_id == peer.id,
            models.A2APeerQuestion.remote_id.is_not(None),
            models.A2APeerQuestion.remote_state.is_(None) | models.A2APeerQuestion.remote_state.not_in(_FINAL),
        )
        .order_by(models.A2APeerQuestion.id)
        .all()
    )
    updates: list[Update] = []
    working = False
    for (task_id,) in rows:
        question = a2a_peer_service.get_question(db, peer, task_id)  # settles it, and picks up an interrupted run
        if question is None or question.remote_id is None:
            continue
        view = a2a_peer_questions.peer_view(question)
        state = a2a_client.AWAITING_APPROVAL_STATE if view.awaiting_approval else view.state
        working = working or state == "working"
        if state != question.remote_state:
            updates.append(Update(id=question.remote_id, state=state, text=view.text))
    return updates[:BATCH], working


def mark_reported(db: Session, peer: models.A2APeer, updates: list[Update]) -> None:
    """Remember the states the asking instance has received (the caller commits)."""
    for update in updates:
        question = known_question(db, peer, update.id)
        if question is not None:
            question.remote_state = update.state


__all__ = [
    "BATCH",
    "CONNECTED_WITHIN",
    "MAX_HOLD_SECONDS",
    "MAX_WAITING_PER_PEER",
    "QUESTION_TTL",
    "REPORTED_STATES",
    "Holds",
    "Update",
    "ask",
    "check",
    "connecting_agent_ids",
    "follow_agent",
    "forget_peer",
    "holds",
    "inbound_peer",
    "is_connected",
    "known_question",
    "mark_reported",
    "receive",
    "set_inbound",
    "updates_to_report",
    "waiting_questions",
]
