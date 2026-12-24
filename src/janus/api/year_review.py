"""Owner-scoped Year in Review for the Memory & Knowledge page."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.year_review import YearReview, YearWrapped, YearWrappedRequest
from janus.services.year_review_service import YearReviewError, YearReviewService
from janus.services.year_wrapped import YearWrappedService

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


@router.post("/wrapped", response_model=YearWrapped)
def wrap_year(
    body: YearWrappedRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Look back on a year: counted numbers with texts by the chat model, which sees topic names and mail subjects."""
    try:
        return YearWrappedService(db).wrapped(user.id, year=body.year, tz_name=body.timezone)
    except YearReviewError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
