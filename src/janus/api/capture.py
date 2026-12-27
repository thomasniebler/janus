"""Quick capture: a phone or script adds tasks with a device token of the ``tasks`` scope, and nothing else."""

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from janus import database
from janus.schemas import capture as capture_schemas
from janus.services import task_capture
from janus.services.device_token_service import DeviceTokenService

router = APIRouter(prefix="/api/capture", tags=["capture"])


@router.post("/tasks", response_model=capture_schemas.TaskCaptureResult, status_code=status.HTTP_201_CREATED)
def capture_tasks(
    payload: capture_schemas.TaskCapture,
    db: Session = Depends(database.get_db),
    authorization: str | None = Header(None),
):
    """Add one task per line of ``text``. The answer repeats only what was sent, never other tasks.

    A web session is not accepted: the app has its own form.
    """
    scheme, _, raw = (authorization or "").partition(" ")
    user = DeviceTokenService(db).authenticate(raw.strip(), "tasks") if scheme.lower() == "bearer" else None
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        tasks = task_capture.capture(db, user.id, payload.text)
    except task_capture.CaptureError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    return capture_schemas.TaskCaptureResult(created=len(tasks), summary="\n".join(task.label for task in tasks))
