"""The history timeline: its switch, the topics with their decisions, and the messages around a decision."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.conversations import MessageResponse
from janus.services import history_timeline
from janus.time_utils import utcnow

router = APIRouter(prefix="/api/history", tags=["history"])


class TimelineSettings(BaseModel):
    """Whether the user's history timeline is switched on."""

    enabled: bool


class TimelineDecision(BaseModel):
    """A decision the utility model noted. ``text`` is model output: plain text for display only."""

    id: int
    text: str
    decided_at: datetime


class TimelineTopic(BaseModel):
    """One bar of the timeline. ``title`` and ``result`` are model output: plain text for display only."""

    key: str
    kind: Literal["thread", "section", "main"]
    title: str
    result: str
    started_at: datetime
    #: ``None`` while the topic is open.
    ended_at: datetime | None
    #: ``faded``: finished and no longer in what Janus reads without searching.
    state: Literal["open", "finished", "faded"]
    #: The thread to open for it; ``None`` for a subject of the main chat.
    thread_id: int | None
    #: The line of finished work that holds its original (``POST /api/conversations/main/episodes/{id}/open``).
    episode_id: int | None
    decisions: list[TimelineDecision]


class Timeline(BaseModel):
    """The topics of the asked days, open ones first, then newest first."""

    days: int
    topics: list[TimelineTopic]


class DecisionContext(BaseModel):
    """A decision with the messages around the one it was made in."""

    decision: TimelineDecision
    conversation_id: int
    #: The message the decision was made in.
    message_id: int
    messages: list[MessageResponse]


@router.get("/settings", response_model=TimelineSettings)
def get_settings(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns whether the user's history timeline is switched on."""
    return TimelineSettings(enabled=history_timeline.is_enabled(db, user.id))


@router.put("/settings", response_model=TimelineSettings)
def put_settings(
    settings: TimelineSettings,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Switches the user's history timeline on or off; what was noted so far stays."""
    return TimelineSettings(enabled=history_timeline.set_enabled(db, user.id, settings.enabled))


@router.get("/timeline", response_model=Timeline)
def get_timeline(
    days: int = Query(history_timeline.DEFAULT_DAYS, ge=1, le=history_timeline.MAX_DAYS),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns the user's topics of the last ``days`` days with their decisions; 404 while switched off."""
    try:
        topics = history_timeline.timeline(db, user.id, utcnow(), days)
    except history_timeline.HistoryTimelineError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.") from error
    history_timeline.start_collecting(user.id)
    return Timeline(days=days, topics=[TimelineTopic.model_validate(topic, from_attributes=True) for topic in topics])


@router.get("/decisions/{decision_id}/context", response_model=DecisionContext)
def get_decision_context(
    decision_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns a decision of the user with the messages around it."""
    try:
        row, messages = history_timeline.context(db, user.id, decision_id)
    except history_timeline.HistoryTimelineError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.") from error
    return DecisionContext(
        decision=TimelineDecision(id=row.id, text=row.text, decided_at=row.decided_at),
        conversation_id=row.conversation_id,
        message_id=row.message_id,
        messages=[MessageResponse.model_validate(message) for message in messages],
    )
