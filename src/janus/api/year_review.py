"""Owner-scoped Year in Review for the Memory & Knowledge page."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.year_review import YearReview
from janus.services.year_review_service import YearReviewError, YearReviewService

router = APIRouter(prefix="/api/year-review", tags=["year-review"])


@router.get("", response_model=YearReview)
def get_year_review(
    year: int | None = Query(default=None, description="Calendar year; the current one when omitted."),
    timezone: str | None = Query(default=None, description="The browser's IANA timezone for calendar days."),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return the current user's year: totals and a timeline grouped by topic."""
    try:
        return YearReviewService(db).review(user.id, year=year, tz_name=timezone)
    except YearReviewError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
