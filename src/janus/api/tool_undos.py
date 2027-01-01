"""Undo for chat tool calls: which calls can still be taken back, and taking one back (web session only)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.tool_undos import ToolUndoInfo
from janus.services import tool_undo
from janus.services.tool_undo_inverses import INVERSES

router = APIRouter(prefix="/api/tool-undos", tags=["tool-undos"])


@router.get("", response_model=list[ToolUndoInfo])
def list_tool_undos(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The owner's tool calls that can still be undone, newest first."""
    return tool_undo.open_for(db, user.id)


@router.post("/{call_id}", response_model=ToolUndoInfo)
def undo_tool_call(
    call_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Take back what one of the owner's tool calls did; works once, for ten minutes after the call."""
    try:
        return tool_undo.undo(db, user, call_id, INVERSES)
    except tool_undo.UnknownUndoError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is nothing to undo for this call.") from error
    except tool_undo.UndoClosedError as error:
        raise HTTPException(status.HTTP_410_GONE, "This can no longer be undone.") from error
    except tool_undo.UndoFailedError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Undo did not work: {error}") from error
