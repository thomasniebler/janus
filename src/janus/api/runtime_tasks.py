"""Tasks endpoints: persisted plan-runtime task state (JAN-204), and taking a task out of the queue."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from janus import database, models, run_retry, security
from janus.delegation_service import cancel_owned_delegation, get_owned_delegation
from janus.schemas.runtime_tasks import (
    RuntimeTaskDetail,
    RuntimeTaskPage,
    RuntimeTaskStatus,
    RunTranscript,
)
from janus.schemas.runtime_triggers import RuntimeTriggerResponse
from janus.services import run_transcript, runtime_task_service
from janus.trigger_cancellation import cancel_run
from janus.trigger_service import get_owned_trigger

router = APIRouter(prefix="/api/runtime/tasks", tags=["runtime-tasks"])

_NOT_FOUND = "task not found"
_NOT_QUEUED = "this run has already started or is over"


@router.get("/", response_model=RuntimeTaskPage)
def list_runtime_tasks(
    source: Literal["trigger", "definition", "delegated"] | None = Query(
        default=None,
        description="'trigger' (ad-hoc runs), 'definition' (runs of a saved definition) or 'delegated'.",
    ),
    status_filter: RuntimeTaskStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return one newest-first page of the user's trigger runs and delegated tasks; cancelled ones only on request."""
    page = runtime_task_service.list_tasks_for_user(
        db, user.id, source=source, status=status_filter, limit=limit, offset=offset
    )
    return RuntimeTaskPage(
        items=page.items,
        total=page.total,
        limit=limit,
        offset=offset,
        has_more=offset + len(page.items) < page.total,
    )


@router.get("/triggers/{trigger_id}", response_model=RuntimeTaskDetail)
def get_trigger_task(
    trigger_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return one trigger run's plan steps and tool trace; another user's run is a 404."""
    detail = runtime_task_service.get_trigger_task_for_user(db, user.id, trigger_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return detail


@router.get("/delegations/{delegation_id}", response_model=RuntimeTaskDetail)
def get_delegated_task(
    delegation_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return one delegated task's plan steps and tool trace; another user's task is a 404."""
    detail = runtime_task_service.get_delegated_task_for_user(db, user.id, delegation_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return detail


@router.get("/triggers/{trigger_id}/transcript", response_model=RunTranscript)
def get_trigger_transcript(
    trigger_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return what a trigger run has said and done so far, also while it runs; another user's run is a 404."""
    run = get_owned_trigger(db, user.id, trigger_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return run_transcript.transcript_for_user(db, user.id, run.task_id)


@router.get("/delegations/{delegation_id}/transcript", response_model=RunTranscript)
def get_delegated_transcript(
    delegation_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return what a delegated task has said and done so far, also while it runs; another user's task is a 404."""
    delegation = get_owned_delegation(db, user.id, delegation_id)
    if delegation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return run_transcript.transcript_for_user(db, user.id, delegation.child_task_id)


@router.delete("/triggers/{trigger_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_trigger_task(
    trigger_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Take a trigger run that is not running out of the queue; it never runs. A running or finished one is a 409."""
    if get_owned_trigger(db, user.id, trigger_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    if not cancel_run(db, user.id, trigger_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_NOT_QUEUED)


@router.post("/triggers/{trigger_id}/retry", response_model=RuntimeTriggerResponse)
def retry_trigger_task(
    trigger_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Queue a run that was given up on once more, with a fresh attempt budget; any other run is a 409."""
    try:
        record = run_retry.retry_run(db, user.id, trigger_id)
    except run_retry.RetryRefusedError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return record


@router.delete("/delegations/{delegation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_delegated_task(
    delegation_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Take a delegated task that has not started out of the queue; a running or finished one is a 409."""
    if get_owned_delegation(db, user.id, delegation_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    if not cancel_owned_delegation(db, user.id, delegation_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_NOT_QUEUED)
