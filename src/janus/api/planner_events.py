"""New events and the calendars they can go into; same ``/api/planner`` prefix as the rest."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import planner as planner_schemas
from janus.services import event_calendars
from janus.services.google_calendar_service import GoogleCalendarWriteError
from janus.services.local_planner_service import LocalPlannerService

router = APIRouter(prefix="/api/planner", tags=["planner"])


@router.get("/event-calendars", response_model=planner_schemas.EventCalendars)
def get_event_calendars(db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)):
    """Returns the calendars the caller's new events can go into, and the one they chose."""
    return event_calendars.overview(db, user.id)


@router.put("/event-calendars", response_model=planner_schemas.EventCalendars)
def choose_event_calendar(
    payload: planner_schemas.EventCalendarChoice,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Chooses the calendar for the caller's new events."""
    try:
        event_calendars.choose_default(db, user.id, payload.calendar_id)
    except event_calendars.UnknownCalendarError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return event_calendars.overview(db, user.id)


@router.post("/local/events", response_model=planner_schemas.PlannerEventItem)
def create_event(
    payload: planner_schemas.LocalPlannerEventCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Creates an event in Janus, or in the Google calendar named by ``calendar_id``; 502 when Google refuses."""
    fields = payload.model_dump(exclude={"calendar_id"})
    if payload.calendar_id is None:
        return LocalPlannerService(db).create_event(user.id, fields)
    try:
        return event_calendars.create(db, user.id, payload.calendar_id, fields)
    except event_calendars.UnknownCalendarError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except GoogleCalendarWriteError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
