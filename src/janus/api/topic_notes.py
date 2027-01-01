"""REST API for the notes on a topic: what matters for that topic only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import topics as topic_schemas
from janus.services import topic_notes

router = APIRouter(prefix="/api/topics", tags=["topics"])


@router.get("/{topic_id}/notes", response_model=list[topic_schemas.TopicNoteResponse])
def list_notes(
    topic_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """What matters for this topic only, the newest first."""
    return topic_notes.notes_of(db, user.id, topic_id)


@router.post("/{topic_id}/notes", response_model=topic_schemas.TopicNoteResponse, status_code=status.HTTP_201_CREATED)
def add_note(
    topic_id: int,
    payload: topic_schemas.TopicNoteText,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Write a note on a topic."""
    try:
        return topic_notes.add(db, user.id, topic_id, payload.text, by_user=True)
    except topic_notes.TopicNoteNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except topic_notes.TopicNoteError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.patch("/{topic_id}/notes/{note_id}", response_model=topic_schemas.TopicNoteResponse)
def edit_note(
    topic_id: int,
    note_id: int,
    payload: topic_schemas.TopicNoteText,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Change what a note says."""
    try:
        return topic_notes.edit(db, user.id, topic_id, note_id, payload.text)
    except topic_notes.TopicNoteNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except topic_notes.TopicNoteError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.delete("/{topic_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(
    topic_id: int,
    note_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Delete a note."""
    try:
        topic_notes.delete(db, user.id, topic_id, note_id)
    except topic_notes.TopicNoteNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
