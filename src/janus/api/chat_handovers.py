"""Where parts of main chat messages went, and the question whether a ticked-off thread should stop."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, model_validator
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.conversations import Handover
from janus.services import thread_handovers, thread_todos
from janus.services.chat_threads import ChatThreadError

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class HandoverMove(BaseModel):
    """Where the words belong: another thread, a new one, or neither for the main chat."""

    thread_id: int | None = None
    new_thread: bool = False

    @model_validator(mode="after")
    def _one_target(self) -> "HandoverMove":
        if self.new_thread and self.thread_id is not None:
            raise ValueError("choose one target")
        return self


class ThreadClose(BaseModel):
    """The answer to "the task is ticked off, stop its thread?"."""

    close: bool


@router.get("/main/handovers", response_model=list[Handover])
def list_handovers(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns which words of the user went from the main chat into which thread, newest first."""
    return thread_handovers.listed(db, user.id)


@router.post("/main/handovers/{handover_id}/move", status_code=status.HTTP_204_NO_CONTENT)
def move_handover(
    handover_id: int,
    payload: HandoverMove,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Moves words to another or a new thread; without a target the client sends them in the main chat itself."""
    row = thread_handovers.owned(db, user.id, handover_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    try:
        target = None if payload.thread_id is None else thread_handovers.owned_thread(db, user.id, payload.thread_id)
        thread_handovers.move(db, row, target, new_thread=payload.new_thread)
    except ChatThreadError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


@router.post("/{conversation_id}/close", status_code=status.HTTP_204_NO_CONTENT)
def answer_close(
    payload: ThreadClose,
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
):
    """Stops a thread whose task was ticked off meanwhile, or lets it finish."""
    thread_todos.answer_close(db, conversation, close=payload.close)
