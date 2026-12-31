"""Where the user's tasks live, and the reminders Janus took from mail; same ``/api/planner`` prefix as the rest."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.connectors.task_lists import TaskListError
from janus.reminder_service import ReminderService
from janus.schemas import planner as planner_schemas
from janus.services import task_moves, task_refresh

router = APIRouter(prefix="/api/planner", tags=["planner"])


@router.get("/task-backends", response_model=planner_schemas.TaskBackends)
def get_task_backends(db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)):
    """Returns the places the caller's tasks can live, and the chosen one, which is asked for news in the background."""
    task_refresh.request(db, user.id)
    return task_moves.overview(db, user.id)


@router.put("/task-backend", response_model=planner_schemas.TaskBackends)
def choose_task_backend(
    payload: planner_schemas.TaskBackendChoice,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Chooses where the caller's tasks live, moving the open ones along if asked; 502 when the service refuses."""
    try:
        task_moves.choose(
            db, user.id, payload.backend.value, move=payload.move, delete_originals=payload.delete_originals
        )
    except TaskListError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    return task_moves.overview(db, user.id)


@router.get("/reminders", response_model=list[planner_schemas.ReminderItem])
def get_reminders(db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)):
    """Returns the caller's open reminders, the next one first, each with the mail it came from."""
    service = ReminderService(db)
    reminders = service.get_active_reminders(user.id)
    mails = service.source_mails(user.id, reminders)
    return [planner_schemas.ReminderItem.from_reminder(row, mails.get(row.source_email_id)) for row in reminders]


@router.post("/reminders/{reminder_id}/complete", status_code=status.HTTP_204_NO_CONTENT)
def complete_reminder(
    reminder_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> None:
    """Ticks off one of the caller's open reminders."""
    if ReminderService(db).complete(user.id, reminder_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reminder not found.")


@router.post("/reminders/{reminder_id}/reopen", status_code=status.HTTP_204_NO_CONTENT)
def reopen_reminder(
    reminder_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> None:
    """Takes back that one of the caller's reminders was ticked off."""
    if ReminderService(db).reopen(user.id, reminder_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reminder not found.")
