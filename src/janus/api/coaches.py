"""Coaches of the signed-in user: their files, questions, verdicts and changes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.coaches import changes as coach_changes
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import service as coach_service
from janus.coaches import sheet as coach_sheet
from janus.coaches import status as coach_status
from janus.coaches import watch as coach_watch
from janus.coaches.plan import PlanError
from janus.connectors.google_drive import SPREADSHEET_MIME, GoogleDriveError
from janus.schemas import coaches as schemas
from janus.services import drive_service

router = APIRouter(prefix="/api/coaches", tags=["coaches"])


def _owned(db: Session, user: models.User, coach_id: int) -> models.Coach:
    coach = coach_service.get_owned(db, user.id, coach_id)
    if coach is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Coach not found.")
    return coach


def _run[T](db: Session, action: Callable[[], T]) -> T:
    """Run ``action`` and turn a refusal into a response the page can show."""
    try:
        return action()
    except GoogleDriveError as error:
        db.rollback()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error)) from error
    except (coach_service.CoachError, PlanError) as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error


@router.get("", response_model=schemas.CoachOverview)
def list_coaches(db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)):
    """All coaches with their current week; answered from storage, without calling Google."""
    return coach_status.get_overview(db, user.id)


@router.post("", response_model=schemas.CoachInfo, status_code=status.HTTP_201_CREATED)
def create_coach(
    payload: schemas.CoachCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Start a coach. A spreadsheet is read once first, so that a coach never starts without a plan."""
    coach = _run(db, lambda: coach_service.create(db, user.id, payload.model_dump()))
    return coach_status.get_info(db, coach)


@router.get("/sheets", response_model=list[schemas.SheetFile])
def search_sheets(
    q: str = Query(default="", max_length=200),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The owner's spreadsheets matching ``q``, last changed first."""
    return _run(db, lambda: drive_service.search(db, user.id, q, 20, mime_type=SPREADSHEET_MIME))


@router.get("/sheets/preview", response_model=schemas.SheetPreview)
def preview_sheet(
    file: str = Query(max_length=500),
    tab: str | None = Query(default=None, max_length=200),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """What a coach would read from a spreadsheet, given its link or id."""
    return _run(db, lambda: coach_sheet.preview(db, user.id, file, tab))


@router.patch("/{coach_id}", response_model=schemas.CoachInfo)
def update_coach(
    coach_id: int,
    payload: schemas.CoachUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Change a coach's settings, or pause and resume it."""
    coach = _owned(db, user, coach_id)
    values = payload.model_dump(exclude_unset=True)
    # Only the goal may be cleared; an explicit null for anything else means "leave it".
    values = {name: value for name, value in values.items() if value is not None or name in ("goal", "goal_date")}
    _run(db, lambda: coach_service.update(db, coach, values))
    return coach_status.get_info(db, coach)


@router.delete("/{coach_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_coach(
    coach_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Delete a coach and its history; a spreadsheet stays as it is."""
    coach = _owned(db, user, coach_id)
    coach_watch.use(db, coach, [])
    coach_service.delete(db, coach)


@router.post("/{coach_id}/refresh", response_model=schemas.CoachInfo)
def refresh_coach(
    coach_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Read the watch and the spreadsheet again, and catch up on what could not be written.

    Failures are in the ``sync_error`` of each.
    """
    coach = _owned(db, user, coach_id)
    coach_watch.read(db, coach, coach_service.naive(None), force=True)
    if coach.source == coach_service.SHEET:
        coach_rhythm.catch_up(db, coach, coach_service.naive(None))
    return coach_status.get_info(db, coach)


@router.put("/{coach_id}/days/{day}", response_model=schemas.CoachInfo)
def report_day(
    coach_id: int,
    day: date,
    payload: schemas.DayReport,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Store how a day went, asked or not. The last day of a week closes the week."""
    coach = _owned(db, user, coach_id)
    _run(db, lambda: coach_rhythm.answer(db, coach, day, payload.model_dump()))
    return coach_status.get_info(db, coach)


@router.post("/{coach_id}/days/{day}/wrong-run", response_model=schemas.CoachInfo)
def refuse_run(
    coach_id: int,
    day: date,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Say that what the watch recorded on a day does not count; the coach then asks as usual."""
    coach = _owned(db, user, coach_id)
    _run(db, lambda: coach_watch.refuse(db, coach, day))
    return coach_status.get_info(db, coach)


@router.put("/{coach_id}/watch", response_model=schemas.CoachInfo)
def choose_watch(
    coach_id: int,
    payload: schemas.WatchChoice,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Choose the sports taken from the watch. None stops using it, and the last coach to stop disconnects it."""
    coach = _owned(db, user, coach_id)
    _run(db, lambda: coach_watch.use(db, coach, list(payload.sports)))
    return coach_status.get_info(db, coach)


@router.post("/{coach_id}/skip", response_model=schemas.CoachInfo)
def skip_question(
    coach_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Skip the open question; nothing happens when it was answered elsewhere."""
    coach = _owned(db, user, coach_id)
    row = coach_rhythm.open_question(db, coach)
    if row is not None:
        _run(db, lambda: coach_rhythm.skip(db, coach, row))
    return coach_status.get_info(db, coach)


@router.post("/{coach_id}/hold", response_model=schemas.CoachInfo)
def answer_hold(
    coach_id: int,
    payload: schemas.HoldAnswer,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Say whether the complaints are gone; with ``full_plan`` every shortening still ahead is taken back."""
    coach = _owned(db, user, coach_id)
    _run(db, lambda: coach_rhythm.settle_hold(db, coach, gone=payload.gone, full_plan=payload.full_plan))
    return coach_status.get_info(db, coach)


@router.post("/{coach_id}/reviews/{review_id}/apply", response_model=schemas.CoachInfo)
def apply_review(
    coach_id: int,
    review_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Shorten the next week as a verdict suggested, for a coach that does not do so on its own."""
    coach = _owned(db, user, coach_id)
    review = db.get(models.CoachReview, review_id)
    if review is None or review.coach_id != coach.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Review not found.")
    if review.cut_status in ("suggested", "pending"):
        coach_changes.shorten_next_week(db, coach, review, coach_service.naive(None))
    return coach_status.get_info(db, coach)


@router.post("/{coach_id}/changes/{change_id}/undo", response_model=schemas.CoachInfo)
def undo_change(
    coach_id: int,
    change_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Put one shortened target back, unless the owner has changed it since."""
    coach = _owned(db, user, coach_id)
    change = db.get(models.CoachChange, change_id)
    if change is None or change.coach_id != coach.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Change not found.")
    _run(db, lambda: coach_changes.undo(db, coach, [change]))
    return coach_status.get_info(db, coach)
