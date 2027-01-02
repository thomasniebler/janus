"""Connecting a Polar watch to a coach: the way to Polar's consent screen and back."""

import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from janus import database, models, request_origin, security
from janus.coaches import service as coach_service
from janus.coaches import watch as coach_watch
from janus.connectors import polar
from janus.schemas import coaches as schemas
from janus.services import watch_service

router = APIRouter(prefix="/api/polar", tags=["coaches"])
logger = logging.getLogger(__name__)

_STATE_TTL = timedelta(minutes=10)


@router.get("/auth-url", response_model=schemas.PolarSignInUrl)
def auth_url(
    coach_id: int,
    request: Request,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Start "Connect Polar" for one coach and return Polar's consent screen."""
    coach = coach_service.get_owned(db, user.id, coach_id)
    if coach is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Coach not found.")
    if not polar.is_configured():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Polar is not configured. Set polar_client_id and polar_client_secret in settings.toml.",
        )
    # Drop expired states first so the table cannot grow without bound.
    db.query(models.OAuthState).filter(models.OAuthState.created_at < datetime.now(UTC) - _STATE_TTL).delete()
    return {"url": watch_service.begin_sign_in(db, coach, request_origin.polar_callback_url(request))}


@router.get("/callback")
def callback(
    request: Request,
    db: Session = Depends(database.get_db),
    user: models.User | None = Depends(security.get_user_or_none),
):
    """Where Polar returns to; redirects to the Coaches page with ``polar=connected`` or ``polar=<error>``.

    The single-use state names the owner and the coach. When the browser is signed in, it must be the same owner, so
    that nobody can be led to connect their watch to another account.
    """
    page = f"{request_origin.public_base_url(request)}/coaches?polar="
    query = request.query_params
    if query.get("error"):
        return RedirectResponse(f"{page}denied")
    oldest = datetime.now(UTC).replace(tzinfo=None) - _STATE_TTL
    taken = watch_service.take_state(db, query.get("state") or "", not_before=oldest)
    if taken is None or not query.get("code") or (user is not None and user.id != taken[0]):
        return RedirectResponse(f"{page}expired")
    user_id, coach_id = taken
    coach = coach_service.get_owned(db, user_id, coach_id)
    if coach is None:
        return RedirectResponse(f"{page}expired")
    try:
        watch_service.finish_sign_in(db, user_id, query["code"], request_origin.polar_callback_url(request))
        coach_watch.use(db, coach, coach.watch_sports or watch_service.DEFAULT_SPORTS)
    except (polar.PolarError, coach_service.CoachError) as error:
        db.rollback()
        logger.warning("Connecting Polar failed: %s", error)
        return RedirectResponse(f"{page}failed")
    return RedirectResponse(f"{page}connected")
