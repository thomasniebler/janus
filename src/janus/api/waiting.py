"""The "Waiting for you" list, and answers to approval requests from outside their chat."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from janus import database, models, parked_approvals, security
from janus.schemas.waiting import ApprovalAnswer, WaitingList
from janus.services import waiting_list

router = APIRouter(prefix="/api/waiting", tags=["waiting"])


@router.get("", response_model=WaitingList)
def get_waiting(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns everything that waits for the user's answer, what blocks work first."""
    return waiting_list.of(db, user)


@router.post("/approvals/{approval_id}", status_code=status.HTTP_204_NO_CONTENT)
def answer_approval(
    approval_id: int,
    payload: ApprovalAnswer,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Approves or declines one waiting tool call (web session only); an approved call runs once, as it was shown."""
    try:
        parked_approvals.answer(db, user.id, approval_id, payload.decision)
    except parked_approvals.ApprovalGoneError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="This request no longer waits for an answer."
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
