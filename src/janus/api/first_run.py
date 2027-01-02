"""The first steps after setup: the page the setup page's admin lands on until they finish or leave it."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import auth as auth_schemas

router = APIRouter(prefix="/api/first-run", tags=["first-run"])


@router.post("/done", response_model=auth_schemas.User)
def finish_first_run(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The first steps are over for this user, finished or skipped; they are not shown again."""
    if user.first_run_pending:
        user.first_run_pending = False
        db.commit()
        db.refresh(user)
    return user
