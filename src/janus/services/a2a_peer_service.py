"""Inbound A2A peers: who may ask this instance questions, with short-lived bearer tokens.

The owner pairs a peer (typically their other Janus instance) and gets a pairing
secret, shown once. The peer trades it at ``POST /api/a2a/token`` for a bearer token
that lives :data:`ACCESS_TOKEN_TTL_SECONDS` and sends that token to the JSON-RPC
endpoint. Only SHA-256 hashes of the secret and of live tokens are stored, so a
leaked database yields neither; disabling, rotating or deleting a peer drops its
tokens at once.

A peer's question never gets the owner's full toolbox: it runs as a *delegated*
child task (``a2a_peer_runtime`` starts it) whose tools are the peer's ``allowed_tool_ids``,
read-only and not locked, then clamped by the owner's unattended tool policy like any
human-absent run. An empty list shares nothing.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import deque
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Query, Session

from janus import event_logger, models
from janus.delegation_service import PEER_TASK_PREFIX, DelegationError, create_delegation, get_owned_delegation
from janus.services import a2a_peer_questions as peer_questions

ACCESS_TOKEN_TTL_SECONDS = 3600
MAX_PEERS_PER_USER = 10
MAX_NAME_CHARS = 80
MAX_QUESTION_CHARS = 4_000
#: Questions one peer may ask a day. Even the low tiers carry a little (one bit, which tools ran); this bounds how
#: much a peer can piece together by asking over and over.
MAX_QUESTIONS_PER_PEER_PER_DAY = 30
SECRET_PREFIX = "jpair_"
TOKEN_PREFIX = "jat_"
#: Wrong pairing secrets one client address may try per minute.
MAX_FAILED_EXCHANGES_PER_MINUTE = 10
_SOURCE = "A2APeers"

_failures: dict[str, deque[float]] = {}
_failures_lock = threading.Lock()


class PeerError(ValueError):
    """A request refused; ``status_code`` is the HTTP status the API answers with."""

    def __init__(self, message: str, status_code: int = 400, *, reason: str = ""):
        """Keep the HTTP status to answer with, and a stable reason a protocol layer may map to fixed text."""
        super().__init__(message)
        self.status_code = status_code
        self.reason = reason


@dataclass(frozen=True)
class CreatedPeer:
    """A peer with the pairing secret that is shown only now."""

    peer: models.A2APeer
    secret: str


@dataclass(frozen=True)
class IssuedToken:
    """A bearer token and how long it lives."""

    token: str
    expires_in: int


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _now() -> datetime:
    """Naive UTC, as the DateTime columns hold it."""
    return datetime.now(UTC).replace(tzinfo=None)


def task_parent_id(peer_id: int) -> str:
    """Return the delegation parent id that marks a peer's task."""
    return f"{PEER_TASK_PREFIX}{peer_id}"


def asked_by_restricted_peer(db: Session, task_id: str | None) -> bool:
    """Whether ``task_id`` runs a peer's question and that peer may not get full answers unasked.

    Such a peer (a colleague's) reads only what Janus stored; one with full answers is the owner's own instance.
    """
    if task_id is None:
        return False
    parent = (
        db.query(models.RuntimeDelegation.parent_task_id)
        .filter(models.RuntimeDelegation.child_task_id == task_id)
        .scalar()
    )
    if not parent or not parent.startswith(PEER_TASK_PREFIX):
        return False
    peer = db.get(models.A2APeer, int(parent.removeprefix(PEER_TASK_PREFIX)))
    return peer is None or peer.auto_tier != "full"


def _clean_name(name: str) -> str:
    cleaned = " ".join(str(name or "").split())
    if not cleaned or len(cleaned) > MAX_NAME_CHARS:
        raise PeerError(f"give the peer a name of at most {MAX_NAME_CHARS} characters", 422)
    return cleaned


def _clean_tools(tool_ids: list[str], shareable: Collection[str]) -> list[str]:
    cleaned = list(dict.fromkeys(str(tool_id).strip() for tool_id in tool_ids if str(tool_id).strip()))
    unknown = [tool_id for tool_id in cleaned if tool_id not in shareable]
    if unknown:
        raise PeerError(f"these tools cannot be shared with a peer: {', '.join(unknown)}", 422)
    return sorted(cleaned)


def _clean_tier(tier: str) -> str:
    try:
        return peer_questions.validate_tier(tier)
    except peer_questions.QuestionError as exc:
        raise PeerError(str(exc), 422) from exc


def _new_secret() -> str:
    return SECRET_PREFIX + secrets.token_urlsafe(32)


def _paired(db: Session) -> Query[models.A2APeer]:
    """Peers with a pairing secret; one that asks over a connection belongs to its remote agent instead."""
    return db.query(models.A2APeer).filter(models.A2APeer.agent_id.is_(None))


def list_peers(db: Session, user: models.User) -> list[models.A2APeer]:
    """Return the user's paired peers, oldest first."""
    return _paired(db).filter(models.A2APeer.user_id == user.id).order_by(models.A2APeer.id).all()


def get_peer(db: Session, user: models.User, peer_id: int) -> models.A2APeer | None:
    """Return one of the user's paired peers, or ``None``."""
    return _paired(db).filter(models.A2APeer.user_id == user.id, models.A2APeer.id == peer_id).first()


def create_peer(
    db: Session,
    user: models.User,
    *,
    name: str,
    allowed_tool_ids: list[str],
    shareable: Collection[str],
    auto_tier: str = "pointer",
    agent_id: int | None = None,
) -> CreatedPeer:
    """Pair a new peer; the secret in the result is never retrievable again.

    ``shareable`` is the set of tool ids a peer may be given (read-only, never locked); anything else is refused.
    ``agent_id`` names the remote agent whose connection the peer asks over; its secret is never handed out.
    """
    if agent_id is None and len(list_peers(db, user)) >= MAX_PEERS_PER_USER:
        raise PeerError(f"at most {MAX_PEERS_PER_USER} peers per user", 422)
    secret = _new_secret()
    peer = models.A2APeer(
        user_id=user.id,
        name=_clean_name(name),
        secret_hash=_hash(secret),
        secret_prefix=secret[: len(SECRET_PREFIX) + 4],
        enabled=True,
        allowed_tool_ids=_clean_tools(allowed_tool_ids, shareable),
        auto_tier=_clean_tier(auto_tier),
        agent_id=agent_id,
    )
    db.add(peer)
    db.flush()
    return CreatedPeer(peer=peer, secret=secret)


def audit(user_id: int, event: str, peer_id: int, **details: object) -> None:
    """Write an ``a2a_peer.*`` event.

    Call it after the transaction commits: the event logger uses its own session, and on file-backed SQLite it
    would wait for the caller's write lock until the busy timeout.
    """
    event_logger.log(
        models.EventType.INFO, _SOURCE, f"a2a_peer.{event}", {"peer_id": peer_id, **details}, user_id=user_id
    )


def _revoke_tokens(db: Session, peer_id: int) -> None:
    db.query(models.A2APeerToken).filter(models.A2APeerToken.peer_id == peer_id).delete(synchronize_session=False)


def update_peer(
    db: Session,
    peer: models.A2APeer,
    *,
    name: str | None = None,
    enabled: bool | None = None,
    allowed_tool_ids: list[str] | None = None,
    shareable: Collection[str] = (),
    auto_tier: str | None = None,
) -> models.A2APeer:
    """Rename, switch on/off, change what the peer may read, or its automatic answer tier.

    Switching off drops live tokens; ``allowed_tool_ids`` needs ``shareable``; a new tier applies to questions
    asked from now on.
    """
    if name is not None:
        peer.name = _clean_name(name)
    if auto_tier is not None:
        peer.auto_tier = _clean_tier(auto_tier)
    if allowed_tool_ids is not None:
        peer.allowed_tool_ids = _clean_tools(allowed_tool_ids, shareable)
    if enabled is not None:
        peer.enabled = enabled
        if not enabled:
            _revoke_tokens(db, peer.id)
    db.flush()
    return peer


def rotate_secret(db: Session, peer: models.A2APeer) -> str:
    """Replace the pairing secret and drop live tokens; the old secret stops working at once."""
    secret = _new_secret()
    peer.secret_hash = _hash(secret)
    peer.secret_prefix = secret[: len(SECRET_PREFIX) + 4]
    _revoke_tokens(db, peer.id)
    db.flush()
    return secret


def _delete_tasks(db: Session, user_id: int, peer_ids: list[int]) -> None:
    """Delete the tasks (and their stored plan state) that peers asked.

    SQLite reuses freed ids, and a task belongs to its peer only through ``a2a-peer:<id>``: a later peer that
    inherited the id would otherwise read answers produced under the old peer's sharing.
    """
    parents = [task_parent_id(peer_id) for peer_id in peer_ids]
    rows = db.query(models.RuntimeDelegation).filter(
        models.RuntimeDelegation.user_id == user_id, models.RuntimeDelegation.parent_task_id.in_(parents)
    )
    child_ids = [row.child_task_id for row in rows]
    if child_ids:
        db.query(models.PlanRuntimeState).filter(
            models.PlanRuntimeState.user_id == user_id, models.PlanRuntimeState.task_id.in_(child_ids)
        ).delete(synchronize_session=False)
    rows.delete(synchronize_session=False)
    peer_questions.delete_for_peers(db, user_id, peer_ids)


def delete_peer(db: Session, peer: models.A2APeer) -> None:
    """Delete the peer, its tokens, the tasks it asked, and the agent reached over its connection."""
    from janus.services import a2a_connection_service  # lazy: that module imports this one

    a2a_connection_service.forget_peer(db, peer)
    _revoke_tokens(db, peer.id)
    _delete_tasks(db, peer.user_id, [peer.id])
    db.delete(peer)
    db.flush()


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete a user's peers and tokens: SQLite does not cascade, and a reused id must not inherit them."""
    peer_ids = [row.id for row in db.query(models.A2APeer.id).filter(models.A2APeer.user_id == user_id)]
    if peer_ids:
        db.query(models.A2APeerToken).filter(models.A2APeerToken.peer_id.in_(peer_ids)).delete(
            synchronize_session=False
        )
        _delete_tasks(db, user_id, peer_ids)
    db.query(models.A2AConnectionQuestion).filter(models.A2AConnectionQuestion.user_id == user_id).delete(
        synchronize_session=False
    )
    db.query(models.A2APeer).filter(models.A2APeer.user_id == user_id).delete(synchronize_session=False)


def has_enabled_peer(db: Session) -> bool:
    """Whether any peer is switched on; the agent card is only published then."""
    return _paired(db).filter(models.A2APeer.enabled.is_(True)).first() is not None


def _too_many_failures(client_key: str) -> bool:
    cutoff = time.monotonic() - 60
    with _failures_lock:
        window = _failures.get(client_key)
        if window is None:
            return False
        while window and window[0] < cutoff:
            window.popleft()
        if not window:  # forget clients that stopped failing, so the table cannot grow without bound
            del _failures[client_key]
            return False
        return len(window) >= MAX_FAILED_EXCHANGES_PER_MINUTE


def _record_failure(client_key: str) -> None:
    with _failures_lock:
        _failures.setdefault(client_key, deque()).append(time.monotonic())


def exchange_secret(db: Session, secret: str, *, client_key: str) -> IssuedToken:
    """Trade a pairing secret for a short-lived bearer token (``401`` for an unknown or switched-off peer)."""
    if _too_many_failures(client_key):
        raise PeerError("too many failed attempts; try again in a minute", 429)
    peer = _paired(db).filter(models.A2APeer.secret_hash == _hash(secret.strip())).first()
    if peer is None or not peer.enabled:
        _record_failure(client_key)
        raise PeerError("invalid pairing secret", 401)
    now = _now()
    # Expired tokens are dropped as they are noticed, so the table stays small without a sweeper.
    db.query(models.A2APeerToken).filter(models.A2APeerToken.expires_at < now).delete(synchronize_session="fetch")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    db.add(
        models.A2APeerToken(
            peer_id=peer.id,
            token_hash=_hash(token),
            expires_at=now + timedelta(seconds=ACCESS_TOKEN_TTL_SECONDS),
        )
    )
    peer.last_token_at = now
    db.flush()
    return IssuedToken(token=token, expires_in=ACCESS_TOKEN_TTL_SECONDS)


def authenticate(db: Session, token: str) -> models.A2APeer | None:
    """Return the enabled peer a live bearer token belongs to, or ``None``."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    row = (
        db.query(models.A2APeerToken)
        .filter(models.A2APeerToken.token_hash == _hash(token), models.A2APeerToken.expires_at > _now())
        .first()
    )
    if row is None:
        return None
    peer = db.get(models.A2APeer, row.peer_id)
    return peer if peer is not None and peer.enabled else None


def queue_question(
    db: Session,
    peer: models.A2APeer,
    question: str,
    *,
    llm_provider: str | None,
    llm_model: str | None,
    remote_id: str | None = None,
) -> models.RuntimeDelegation:
    """Persist a peer's question as a queued, read-only delegated task of the peer's owner (not yet running).

    ``remote_id`` is the asking instance's id of a question collected over a connection.
    """
    if not peer.allowed_tool_ids:
        raise PeerError(
            "this peer is not allowed to read anything; the owner has to share tools with it",
            403,
            reason="nothing_shared",
        )
    asked_today = (
        db.query(models.A2APeerQuestion)
        .filter(
            models.A2APeerQuestion.peer_id == peer.id,
            models.A2APeerQuestion.created_at >= _now() - timedelta(days=1),
        )
        .count()
    )
    if asked_today >= MAX_QUESTIONS_PER_PEER_PER_DAY:
        raise PeerError(
            f"at most {MAX_QUESTIONS_PER_PEER_PER_DAY} questions a day; try again later", 429, reason="daily_limit"
        )
    try:
        record = create_delegation(
            db,
            owner_id=peer.user_id,
            parent_task_id=task_parent_id(peer.id),
            objective=question,
            requested_tool_ids=(),
            allowed_tool_ids=peer.allowed_tool_ids,
            llm_provider=llm_provider,
            llm_model=llm_model,
        )
    except DelegationError as exc:
        raise PeerError(str(exc), 429, reason="busy") from exc
    peer_questions.create(db, peer, record.delegation_id, question, remote_id=remote_id)
    peer.last_request_at = _now()
    peer.request_count = (peer.request_count or 0) + 1
    db.commit()
    audit(peer.user_id, "question", peer.id, delegation_id=record.delegation_id, chars=len(question))
    return record


def get_question(db: Session, peer: models.A2APeer, task_id: str) -> models.A2APeerQuestion | None:
    """Return a question, settled, only if this peer asked it (anything else reads as missing)."""
    record = get_owned_delegation(db, peer.user_id, task_id)  # also requeues or fails an interrupted run
    if record is None or record.parent_task_id != task_parent_id(peer.id):
        return None
    question = (
        db.query(models.A2APeerQuestion)
        .filter(models.A2APeerQuestion.delegation_id == task_id, models.A2APeerQuestion.peer_id == peer.id)
        .first()
    )
    if question is None:
        # A peer task started before answer tiers existed has no question row: record it now, under the peer's
        # current tier, instead of losing its answer.
        question = peer_questions.create(db, peer, task_id, record.objective)
        db.flush()
    peer_questions.refresh(db, question)
    db.commit()
    return question


def answer_text(record: models.RuntimeDelegation) -> str:
    """Return the model's answer without the audit header (tool ids, model) of the stored result."""
    result = record.result or ""
    head, separator, body = result.partition("\n\n")
    return (body if separator else head).strip()


__all__ = [
    "ACCESS_TOKEN_TTL_SECONDS",
    "MAX_QUESTION_CHARS",
    "PEER_TASK_PREFIX",
    "CreatedPeer",
    "IssuedToken",
    "PeerError",
    "answer_text",
    "audit",
    "asked_by_restricted_peer",
    "authenticate",
    "create_peer",
    "delete_all_for_user",
    "delete_peer",
    "exchange_secret",
    "get_peer",
    "get_question",
    "has_enabled_peer",
    "list_peers",
    "rotate_secret",
    "queue_question",
    "task_parent_id",
    "update_peer",
]
