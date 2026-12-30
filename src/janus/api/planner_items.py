"""Deleting Janus-owned planner tasks and events (JAN-221).

Kept apart from ``planner.py`` (a baselined size hotspot); same ``/api/planner``
prefix, so the routes sit next to the local task and event CRUD.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.connectors.task_lists import TaskListError
from janus.services import planner_item_deletion, task_sync

router = APIRouter(prefix="/api/planner", tags=["planner"])

_DELETERS = {"tasks": task_sync.delete_task, "events": planner_item_deletion.delete_local_event}


@router.delete("/local/{kind}/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_local_item(
    kind: Literal["tasks", "events"],
    item_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> None:
    """Delete one of the caller's tasks (its subtasks move up a level) or local events; 404 otherwise.

    A task of Google Tasks or Microsoft To Do is deleted there too; 502 when the service refuses, and it is kept.
    """
    try:
        is_deleted = _DELETERS[kind](db, user.id, item_id)
    except TaskListError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    if not is_deleted:
        noun = "task" if kind == "tasks" else "event"
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Local planner {noun} not found.")
