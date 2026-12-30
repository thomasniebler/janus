"""Finished work in the main chat: the lines that stand for done threads and finished subjects."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.conversations import MessageResponse
from janus.services import chat_episodes
from janus.time_utils import utcnow

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

#: Messages of an original the client gets at once.
MAX_ORIGINAL_MESSAGES = 60


class Episode(BaseModel):
    """One line of finished work. ``title`` and ``result`` are model output: plain text for display only."""

    id: int
    kind: Literal["thread", "section"]
    title: str
    result: str
    happened_at: datetime
    #: The done thread it stands for; ``None`` for a subject of the main chat.
    thread_id: int | None
    #: The messages of the main chat it stands for; ``None`` for a thread.
    first_message_id: int | None
    last_message_id: int | None
    #: 0 when fresh, towards 1 the closer it is to leaving the chat.
    fade: float
    fades_at: datetime

    @classmethod
    def of(cls, row: models.ChatEpisode, now: datetime) -> "Episode":
        """The line as the client shows it at ``now``."""
        is_thread = row.kind == chat_episodes.THREAD
        return cls(
            id=row.id,
            kind="thread" if is_thread else "section",
            title=row.title,
            result=row.result,
            happened_at=row.happened_at,
            thread_id=row.conversation_id if is_thread else None,
            first_message_id=None if is_thread else row.first_message_id,
            last_message_id=None if is_thread else row.last_message_id,
            fade=round(chat_episodes.fade(row, now), 3),
            fades_at=chat_episodes.fades_at(row),
        )


class EpisodeOriginal(BaseModel):
    """A line with the messages of the main chat it stands for (none for a thread: the client opens it)."""

    episode: Episode
    messages: list[MessageResponse]


@router.get("/main/episodes", response_model=list[Episode])
def list_episodes(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns the finished work that has not faded from the main chat, oldest first."""
    if chat_episodes.sync_threads(db, user.id):
        chat_episodes.start_writing(user.id)
    now = utcnow()
    return [Episode.of(row, now) for row in chat_episodes.active(db, user.id, now)]


@router.post("/main/episodes/{episode_id}/open", response_model=EpisodeOriginal)
def open_episode(
    episode_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns the original of a line; opening it keeps the line in the chat for another while."""
    try:
        row = chat_episodes.owned(db, user.id, episode_id)
    except chat_episodes.ChatEpisodeError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.") from error
    messages = (
        chat_episodes.original_messages(db, row, MAX_ORIGINAL_MESSAGES) if row.kind == chat_episodes.SECTION else []
    )
    answer = [MessageResponse.model_validate(message) for message in messages]
    now = utcnow()
    chat_episodes.recall(db, row, now)
    return EpisodeOriginal(episode=Episode.of(row, now), messages=answer)
