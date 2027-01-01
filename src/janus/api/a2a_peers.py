"""A2A server routes: the owner's peer management, and the public card, token and JSON-RPC endpoints."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from janus import a2a_peer_runtime, a2a_server, database, models, security
from janus.schemas import a2a as schemas
from janus.services import a2a_connection_service as connections
from janus.services import a2a_peer_questions as peer_questions
from janus.services import a2a_peer_service as peers

router = APIRouter(prefix="/api/a2a/peers", tags=["a2a-server"])
public_router = APIRouter(tags=["a2a-server"])

MAX_RPC_BODY_BYTES = 64 * 1024
#: Five answers of 20,000 characters, up to four bytes each, with room for JSON escapes.
MAX_CONNECT_BODY_BYTES = 512 * 1024
_HOLD_STEP_SECONDS = 0.25
_NO_STORE = {"Cache-Control": "no-store"}


def _response(peer: models.A2APeer) -> schemas.A2APeerResponse:
    return schemas.A2APeerResponse(
        id=peer.id,
        name=peer.name,
        enabled=peer.enabled,
        secret_prefix=peer.secret_prefix,
        allowed_tool_ids=list(peer.allowed_tool_ids or []),
        auto_tier=peer.auto_tier or "pointer",
        last_token_at=peer.last_token_at,
        last_request_at=peer.last_request_at,
        request_count=peer.request_count or 0,
        created_at=peer.created_at,
        updated_at=peer.updated_at,
    )


def _get_or_404(db: Session, user: models.User, peer_id: int) -> models.A2APeer:
    peer = peers.get_peer(db, user, peer_id)
    if peer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Peer not found")
    return peer


def _raise(exc: peers.PeerError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/shareable-tools", response_model=list[schemas.A2AShareableTool])
def shareable_tools(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> list[schemas.A2AShareableTool]:
    """List the tools a peer may be allowed to use (read-only, never locked)."""
    unavailable = a2a_peer_runtime.unavailable_tools(db, user)
    return [
        schemas.A2AShareableTool(id=tool_id, name=name, available=tool_id not in unavailable)
        for tool_id, name in sorted(a2a_peer_runtime.shareable_tools().items())
    ]


def _question_response(question: models.A2APeerQuestion, names: dict[int, str]) -> schemas.A2APeerQuestionResponse:
    return schemas.A2APeerQuestionResponse(
        id=question.id,
        peer_id=question.peer_id,
        peer_name=names.get(question.peer_id, "Unknown peer"),
        question=question.question,
        auto_tier=question.auto_tier,
        status=question.status,
        has_context=question.has_context,
        pointer=question.pointer,
        draft=question.draft if question.status == peer_questions.AWAITING else None,
        answer=question.answer,
        sent=peer_questions.sent_text(question),
        expires_at=question.expires_at,
        decided_at=question.decided_at,
        created_at=question.created_at,
    )


def _peer_names(db: Session, user: models.User) -> dict[int, str]:
    # Not peers.list_peers: that leaves out the ones asking over a connection.
    return {peer.id: peer.name for peer in db.query(models.A2APeer).filter(models.A2APeer.user_id == user.id)}


@router.get("/questions", response_model=list[schemas.A2APeerQuestionResponse])
def list_questions(
    status_filter: schemas.QuestionStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> list[schemas.A2APeerQuestionResponse]:
    """The questions peers asked, newest first: what was asked, found, and sent (the owner's transparency log)."""
    rows = peer_questions.list_for_user(db, user, status=status_filter)
    db.commit()
    names = _peer_names(db, user)
    return [_question_response(row, names) for row in rows]


def _decide(
    db: Session, user: models.User, question_id: int, decide: Callable[[models.A2APeerQuestion], object]
) -> schemas.A2APeerQuestionResponse:
    question = peer_questions.get_for_user(db, user, question_id)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    try:
        decide(question)
    except peer_questions.QuestionError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    peer_questions.audit_decision(question)
    return _question_response(question, _peer_names(db, user))


@router.post("/questions/{question_id}/approve", response_model=schemas.A2APeerQuestionResponse)
def approve_question(
    question_id: int,
    payload: schemas.A2APeerQuestionApprove,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2APeerQuestionResponse:
    """Send the draft (or the edited ``answer``) to the peer."""
    return _decide(db, user, question_id, lambda q: peer_questions.approve(db, q, payload.answer))


@router.post("/questions/{question_id}/decline", response_model=schemas.A2APeerQuestionResponse)
def decline_question(
    question_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2APeerQuestionResponse:
    """Tell the peer the owner will not answer."""
    return _decide(db, user, question_id, lambda q: peer_questions.decline(db, q))


@router.get("", response_model=list[schemas.A2APeerResponse])
def list_peers(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> list[schemas.A2APeerResponse]:
    """List the user's paired peers."""
    return [_response(peer) for peer in peers.list_peers(db, user)]


@router.post("", response_model=schemas.A2APeerSecretResponse, status_code=status.HTTP_201_CREATED)
def create_peer(
    payload: schemas.A2APeerCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2APeerSecretResponse:
    """Pair a peer; the response is the only time its pairing secret is shown."""
    try:
        created = peers.create_peer(
            db,
            user,
            name=payload.name,
            allowed_tool_ids=payload.allowed_tool_ids,
            shareable=a2a_peer_runtime.shareable_tools(),
            auto_tier=payload.auto_tier,
        )
    except peers.PeerError as exc:
        db.rollback()
        raise _raise(exc) from exc
    db.commit()
    peers.audit(user.id, "paired", created.peer.id)
    return schemas.A2APeerSecretResponse(peer=_response(created.peer), secret=created.secret)


@router.patch("/{peer_id}", response_model=schemas.A2APeerResponse)
def update_peer(
    peer_id: int,
    payload: schemas.A2APeerUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2APeerResponse:
    """Rename a peer, switch it on or off, or change what it may read."""
    peer = _get_or_404(db, user, peer_id)
    try:
        peers.update_peer(
            db,
            peer,
            name=payload.name,
            enabled=payload.enabled,
            allowed_tool_ids=payload.allowed_tool_ids,
            shareable=a2a_peer_runtime.shareable_tools(),
            auto_tier=payload.auto_tier,
        )
    except peers.PeerError as exc:
        db.rollback()
        raise _raise(exc) from exc
    db.commit()
    return _response(peer)


@router.post("/{peer_id}/rotate-secret", response_model=schemas.A2APeerSecretResponse)
def rotate_peer_secret(
    peer_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2APeerSecretResponse:
    """Issue a new pairing secret; the old one and every live token stop working."""
    peer = _get_or_404(db, user, peer_id)
    secret = peers.rotate_secret(db, peer)
    db.commit()
    peers.audit(user.id, "rotated", peer.id)
    return schemas.A2APeerSecretResponse(peer=_response(peer), secret=secret)


@router.delete("/{peer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_peer(
    peer_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> Response:
    """Unpair a peer and drop its tokens."""
    peers.delete_peer(db, _get_or_404(db, user, peer_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@public_router.get("/.well-known/agent-card.json")
def agent_card(db: Session = Depends(database.get_db)) -> JSONResponse:
    """The public agent card; it exists only while at least one peer is switched on."""
    if not peers.has_enabled_peer(db):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return JSONResponse(a2a_server.agent_card())


@public_router.post("/api/a2a/token", response_model=schemas.A2ATokenResponse)
def issue_token(
    payload: schemas.A2ATokenRequest, request: Request, response: Response, db: Session = Depends(database.get_db)
) -> schemas.A2ATokenResponse:
    """Trade a pairing secret for a short-lived bearer token."""
    response.headers.update(_NO_STORE)
    client_key = request.client.host if request.client else "unknown"
    try:
        issued = peers.exchange_secret(db, payload.client_secret.get_secret_value(), client_key=client_key)
    except peers.PeerError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc), headers=_NO_STORE) from exc
    db.commit()
    return schemas.A2ATokenResponse(access_token=issued.token, expires_in=issued.expires_in)


def _bearer_peer(request: Request, db: Session) -> models.A2APeer:
    header = request.headers.get("authorization", "")
    peer = peers.authenticate(db, header[7:].strip()) if header.lower().startswith("bearer ") else None
    if peer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return peer


@public_router.post("/api/a2a/rpc")
# Reads the raw body, so it stays async; every use of the session is inside run_in_threadpool.
async def rpc(  # nosemgrep: janus-async-route-with-session
    request: Request, db: Session = Depends(database.get_db)
) -> JSONResponse:
    """The A2A JSON-RPC endpoint; bearer tokens come from ``/api/a2a/token``."""
    body = await request.body()
    if len(body) > MAX_RPC_BODY_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Request too large")
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": a2a_server.PARSE_ERROR, "message": "invalid JSON"}}
        )

    def answer() -> dict[str, Any]:
        return a2a_server.handle(db, _bearer_peer(request, db), payload)

    return JSONResponse(await run_in_threadpool(answer), headers=_NO_STORE)


@public_router.post("/api/a2a/connect")
# A long poll that holds no worker thread; every use of the session is inside run_in_threadpool.
async def connect(  # nosemgrep: janus-async-route-with-session
    request: Request, db: Session = Depends(database.get_db)
) -> JSONResponse:
    """Where a paired Janus that nobody can call collects its questions and reports answers (long poll).

    The request is held for up to ``wait_seconds`` until a question waits. No database transaction or worker
    thread is held meanwhile.
    """
    peer_id = (await run_in_threadpool(_bearer_peer, request, db)).id
    body = await request.body()
    if len(body) > MAX_CONNECT_BODY_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Request too large")
    try:
        poll = schemas.A2AConnectionPoll.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid poll") from exc
    updates = [connections.Update(update.id, update.state, update.text) for update in poll.updates]

    def receive() -> None:
        connections.receive(db, _bearer_peer(request, db), updates)
        db.commit()

    def collect() -> list[dict[str, str]]:
        peer = _bearer_peer(request, db)  # again: the owner may have cut the peer off while the poll was held
        try:
            return connections.waiting_questions(db, peer.id)
        finally:
            db.rollback()

    await run_in_threadpool(receive)
    number = connections.holds.begin(peer_id)
    deadline = time.monotonic() + poll.wait_seconds
    while True:
        seen = connections.holds.seen(peer_id)
        questions = await run_in_threadpool(collect)
        while not questions and connections.holds.seen(peer_id) == seen:
            if time.monotonic() >= deadline or connections.holds.ended(peer_id, number):
                break
            if await request.is_disconnected():
                break
            await asyncio.sleep(_HOLD_STEP_SECONDS)
        else:
            if not questions:
                continue  # one arrived: look again
        return JSONResponse({"questions": questions}, headers=_NO_STORE)
