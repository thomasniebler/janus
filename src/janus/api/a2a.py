"""Authenticated management API for the user's remote A2A agents (JAN-404)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from janus import a2a_peer_runtime, database, models, security
from janus.schemas import a2a as schemas
from janus.services import a2a_connection_service, a2a_peer_service, a2a_pending_service
from janus.services.a2a_client import A2AError
from janus.services.a2a_service import A2AService
from janus.workers import a2a_connection

router = APIRouter(prefix="/api/tools/a2a-agents", tags=["tools"])


def _response(db: Session, agent: models.A2AAgent) -> schemas.A2AAgentResponse:
    card = agent.card or {}
    inbound = a2a_connection_service.inbound_peer(db, agent)
    return schemas.A2AAgentResponse(
        id=agent.id,
        name=agent.name,
        base_url=agent.base_url,
        enabled=agent.enabled,
        card_name=card.get("name"),
        card_description=card.get("description"),
        protocol_version=card.get("protocol_version"),
        skills=[schemas.A2AAgentSkill(**skill) for skill in card.get("skills") or []],
        rpc_url=agent.rpc_url,
        token_configured=bool(agent.encrypted_token),
        pairing_configured=bool(agent.encrypted_pairing_secret),
        last_error=agent.last_error,
        last_checked_at=agent.last_checked_at,
        connects_itself=agent.peer_id is not None,
        inbound=(
            schemas.A2AInbound(
                enabled=inbound.enabled,
                allowed_tool_ids=list(inbound.allowed_tool_ids or []),
                auto_tier=inbound.auto_tier,
            )
            if inbound is not None
            else None
        ),
        connected=a2a_connection_service.is_connected(agent),
        connection_seen_at=agent.connection_seen_at,
        connection_error=agent.connection_error,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


def _get_or_404(db: Session, user: models.User, agent_id: int) -> models.A2AAgent:
    agent = A2AService(db).get_agent(user, agent_id)
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Remote agent not found")
    return agent


@router.get("", response_model=list[schemas.A2AAgentResponse])
def list_agents(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> list[schemas.A2AAgentResponse]:
    """List the user's remote agents."""
    return [_response(db, agent) for agent in A2AService(db).list_agents(user)]


@router.get("/pending", response_model=list[schemas.A2APendingAnswerResponse])
def list_pending_answers(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> list[schemas.A2APendingAnswerResponse]:
    """Questions to remote agents whose answers Janus is still waiting for."""
    return [
        schemas.A2APendingAnswerResponse(
            id=row.id,
            agent_id=row.agent_id,
            prompt=row.prompt,
            next_check_at=row.next_check_at,
            give_up_at=row.give_up_at,
            last_error=row.last_error,
            created_at=row.created_at,
        )
        for row in a2a_pending_service.list_pending(db, user)
    ]


@router.post("", response_model=schemas.A2AAgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: schemas.A2AAgentCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2AAgentResponse:
    """Register a remote agent (switched off) and fetch its card; a failed fetch shows in ``last_error``."""
    token = payload.token.get_secret_value() if payload.token else None
    pairing = payload.pairing_secret.get_secret_value() if payload.pairing_secret else None
    try:
        agent = A2AService(db).create_agent(
            user, name=payload.name, base_url=payload.base_url, token=token, pairing_secret=pairing
        )
    except A2AError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return _response(db, agent)


@router.patch("/{agent_id}", response_model=schemas.A2AAgentResponse)
def update_agent(
    agent_id: int,
    payload: schemas.A2AAgentUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2AAgentResponse:
    """Rename, move, switch on/off, or change the token of a remote agent."""
    agent = _get_or_404(db, user, agent_id)
    if payload.token is not None and payload.clear_token:
        raise HTTPException(status_code=422, detail="Send either a new token or clear_token, not both.")
    if payload.pairing_secret is not None and payload.clear_pairing_secret:
        raise HTTPException(
            status_code=422, detail="Send either a new pairing secret or clear_pairing_secret, not both."
        )
    changes = payload.model_dump(
        exclude_unset=True, exclude={"token", "clear_token", "pairing_secret", "clear_pairing_secret"}
    )
    if payload.token is not None:
        changes["token"] = payload.token.get_secret_value()
    elif payload.clear_token:
        changes["token"] = None
    if payload.pairing_secret is not None:
        changes["pairing_secret"] = payload.pairing_secret.get_secret_value()
    elif payload.clear_pairing_secret:
        changes["pairing_secret"] = None
    try:
        A2AService(db).update_agent(agent, changes)
    except A2AError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return _response(db, agent)


@router.post("/{agent_id}/refresh", response_model=schemas.A2AAgentResponse)
def refresh_agent(
    agent_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2AAgentResponse:
    """Fetch the agent card again; a failure switches the agent off and shows in ``last_error``."""
    agent = A2AService(db).refresh(_get_or_404(db, user, agent_id))
    db.commit()
    return _response(db, agent)


@router.put("/{agent_id}/inbound", response_model=schemas.A2AAgentResponse)
def set_inbound(
    agent_id: int,
    payload: schemas.A2AInbound,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> schemas.A2AAgentResponse:
    """Decide whether a paired Janus may ask this one too, over a connection this instance opens and holds."""
    agent = _get_or_404(db, user, agent_id)
    try:
        peer = a2a_connection_service.set_inbound(
            db,
            user,
            agent,
            enabled=payload.enabled,
            allowed_tool_ids=payload.allowed_tool_ids,
            auto_tier=payload.auto_tier,
            shareable=a2a_peer_runtime.shareable_tools(),
        )
    except a2a_peer_service.PeerError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    db.commit()
    a2a_peer_service.audit(user.id, "connection_on" if payload.enabled else "connection_off", peer.id)
    if payload.enabled:
        a2a_connection.start_connection_worker(agent.id)
    return _response(db, agent)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(
    agent_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> Response:
    """Delete a remote agent and its tool policy."""
    agent = _get_or_404(db, user, agent_id)
    if agent.peer_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This agent connects by itself. Switch it off here, or unpair it under Janus peers.",
        )
    A2AService(db).delete_agent(agent)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
