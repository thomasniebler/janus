"""A2A server routes: the owner's peer management, and the public card, token and JSON-RPC endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from janus import a2a_peer_runtime, a2a_server, database, models, security
from janus.schemas import a2a as schemas
from janus.services import a2a_peer_service as peers

router = APIRouter(prefix="/api/a2a/peers", tags=["a2a-server"])
public_router = APIRouter(tags=["a2a-server"])

MAX_RPC_BODY_BYTES = 64 * 1024
_NO_STORE = {"Cache-Control": "no-store"}


def _response(peer: models.A2APeer) -> schemas.A2APeerResponse:
    return schemas.A2APeerResponse(
        id=peer.id,
        name=peer.name,
        enabled=peer.enabled,
        secret_prefix=peer.secret_prefix,
        allowed_tool_ids=list(peer.allowed_tool_ids or []),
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
def shareable_tools(user: models.User = Depends(security.get_current_user)) -> list[schemas.A2AShareableTool]:
    """List the tools a peer may be allowed to use (read-only, never locked)."""
    return [
        schemas.A2AShareableTool(id=tool_id, name=name)
        for tool_id, name in sorted(a2a_peer_runtime.shareable_tools().items())
    ]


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


@public_router.post("/api/a2a/rpc")
async def rpc(request: Request, db: Session = Depends(database.get_db)) -> JSONResponse:
    """The A2A JSON-RPC endpoint; bearer tokens come from ``/api/a2a/token``."""
    header = request.headers.get("authorization", "")
    peer = peers.authenticate(db, header[7:].strip()) if header.lower().startswith("bearer ") else None
    if peer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    body = await request.body()
    if len(body) > MAX_RPC_BODY_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Request too large")
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": a2a_server.PARSE_ERROR, "message": "invalid JSON"}}
        )
    return JSONResponse(a2a_server.handle(db, peer, payload), headers=_NO_STORE)
