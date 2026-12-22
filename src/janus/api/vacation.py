"""Vacation mode of the signed-in user."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import vacation as schemas
from janus.services import vacation_service, vacation_status
from janus.services.email_service import EmailService

router = APIRouter(prefix="/api/vacation", tags=["vacation"])


def _change(
    db: Session, user: models.User, period_id: int, change: Callable[[models.VacationPeriod], None]
) -> schemas.VacationStatus:
    period = vacation_service.get_owned(db, user.id, period_id)
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vacation not found.")
    try:
        change(period)
    except vacation_service.VacationError as error:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return vacation_status.get_status(db, user)


@router.get("", response_model=schemas.VacationStatus)
def get_vacation(db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)):
    """The current or next vacation, proposals from the calendar, and whether urgent alerts can be sent."""
    return vacation_status.get_status(db, user)


@router.post("/periods", response_model=schemas.VacationStatus, status_code=status.HTTP_201_CREATED)
def create_period(
    payload: schemas.VacationCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Plan a vacation; one that starts today starts now."""
    try:
        vacation_service.plan(db, user.id, payload.start_date, payload.end_date, payload.timezone)
    except vacation_service.VacationError as error:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return vacation_status.get_status(db, user)


@router.patch("/periods/{period_id}", response_model=schemas.VacationStatus)
def update_period(
    period_id: int,
    payload: schemas.VacationDates,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Change the dates of a planned vacation, or the last day of an active one."""
    return _change(
        db, user, period_id, lambda p: vacation_service.reschedule(db, p, payload.start_date, payload.end_date)
    )


@router.post("/periods/{period_id}/confirm", response_model=schemas.VacationStatus)
def confirm_period(
    period_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Accept a vacation found in the calendar."""
    return _change(db, user, period_id, lambda p: vacation_service.confirm(db, p))


@router.post("/periods/{period_id}/dismiss", response_model=schemas.VacationStatus)
def dismiss_period(
    period_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Decline a vacation found in the calendar."""
    return _change(db, user, period_id, lambda p: vacation_service.dismiss(db, p))


@router.post("/periods/{period_id}/end", response_model=schemas.VacationStatus)
def end_period(
    period_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """End an active vacation now and prepare its digest, or cancel a planned one."""
    return _change(db, user, period_id, lambda p: vacation_service.end(db, p))


@router.put("/settings", response_model=schemas.VacationStatus)
def update_settings(
    payload: schemas.VacationSettingsUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Store the VIP senders."""
    preference = EmailService(db).get_notification_preference(user)
    preference.vacation_vip_senders = payload.vip_senders.strip() or None
    db.commit()
    return vacation_status.get_status(db, user)
