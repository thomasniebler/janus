"""REST API router for structured topic tracking."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import topics as topic_schemas
from janus.services import artifacts, knowledge_groups, topic_backfill, topic_knowledge, topic_links, topic_notes
from janus.services.topic_service import TOPIC_UPDATE_UNSET, TopicService

router = APIRouter(prefix="/api/topics", tags=["topics"])


def _parse_status(raw_status: str | None) -> models.TopicStatus | None:
    if raw_status is None:
        return None
    try:
        return models.TopicStatus(raw_status)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="status must be one of: candidate, active, snoozed, resolved, ignored",
        ) from exc


@router.get("/", response_model=list[topic_schemas.TopicSummary])
def list_topics(
    query: str | None = Query(default=None),
    status_value: str | None = Query(alias="status", default=None),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """List tracked topics for the authenticated user."""
    service = TopicService(db)
    return service.list_topics(user.id, query=query, status=_parse_status(status_value), limit=limit)


@router.get("/overview", response_model=topic_schemas.TopicsOverview)
def get_overview(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Every topic and every knowledge entry, and which belong together."""
    TopicService(db).refresh_expired_snoozes(user.id)
    return topic_knowledge.overview(db, user.id)


@router.post("/knowledge", response_model=topic_schemas.KnowledgeRef, status_code=status.HTTP_201_CREATED)
def create_knowledge(
    payload: topic_schemas.KnowledgeCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Create a concept with its page, linked to a topic if one is given; an existing entry by that name is taken."""
    try:
        entity = topic_knowledge.create_concept(db, user.id, payload.name, payload.topic_id)
    except topic_links.TopicLinkError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return {"id": entity.id, "title": entity.name, "type": entity.entity_type}


@router.post("/knowledge/groups/decisions", status_code=status.HTTP_204_NO_CONTENT)
def decide_groups(
    payload: topic_schemas.GroupDecisions,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Accept or dismiss suggested groups, all or none of them."""
    try:
        knowledge_groups.decide(
            db, user.id, [knowledge_groups.Decision(**row.model_dump()) for row in payload.decisions]
        )
    except knowledge_groups.GroupError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/knowledge/groups/again", response_model=topic_schemas.SortingAgain)
def sort_again(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Let Janus think again about the entries without a group, with its next run."""
    return knowledge_groups.ask_again(db, user.id)


@router.patch("/knowledge/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def rename_group(
    group_id: int,
    payload: topic_schemas.GroupName,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Rename a group; one that has the name already takes its entries in."""
    try:
        knowledge_groups.rename(db, user.id, group_id, payload.name)
    except knowledge_groups.GroupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/knowledge/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Dissolve a group; its entries stay, without a group."""
    try:
        knowledge_groups.dissolve(db, user.id, group_id)
    except knowledge_groups.GroupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.put("/knowledge/{entity_id}/place", status_code=status.HTTP_204_NO_CONTENT)
def place_knowledge(
    entity_id: int,
    payload: topic_schemas.EntryPlace,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Put an entry into a group, into none, or away."""
    try:
        knowledge_groups.place(db, user.id, entity_id, group=payload.group, put_away=payload.put_away)
    except knowledge_groups.GroupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/knowledge/{entity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_knowledge(
    entity_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Delete a knowledge entry that no source mentions, with its page."""
    try:
        topic_knowledge.delete_entry(db, user.id, entity_id)
    except topic_links.TopicLinkError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except topic_knowledge.EntryInUseError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.put("/{topic_id}/knowledge/{entity_id}", status_code=status.HTTP_204_NO_CONTENT)
def link_knowledge(
    topic_id: int,
    entity_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Link a knowledge entry to a topic; it may be linked to others as well."""
    try:
        topic_knowledge.link(db, user.id, topic_id, entity_id)
    except topic_links.TopicLinkError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{topic_id}/knowledge/{entity_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_knowledge(
    topic_id: int,
    entity_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Take a knowledge entry out of a topic; both stay."""
    try:
        topic_knowledge.unlink(db, user.id, topic_id, entity_id)
    except topic_links.TopicLinkError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/links", response_model=topic_schemas.TopicRef | None)
def set_link(
    payload: topic_schemas.TopicLink,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Put a thread, a task or an automation under a topic, or take it out."""
    try:
        return topic_links.set_topic(db, user.id, payload.kind, payload.item_id, payload.topic_id)
    except topic_links.TopicLinkError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{topic_id}/contents", response_model=topic_schemas.TopicContents)
def get_topic_contents(
    topic_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Everything that belongs to one topic: threads, tasks, automations, and the mail and events about it."""
    try:
        found = topic_links.contents(db, user.id, topic_id)
        return {
            **found,
            "artifacts": artifacts.list_all(db, user.id, topic_id=topic_id),
            "suggested_knowledge": topic_knowledge.suggested(db, user.id, topic_id),
        }
    except topic_links.TopicLinkError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{topic_id}/backfill", response_model=topic_schemas.BackfillPreview)
def preview_backfill(
    topic_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """What older mail and which existing topics fit a group; changes nothing."""
    try:
        found = topic_backfill.preview(db, user.id, topic_id)
    except topic_backfill.BackfillError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"mail_count": len(found.mail_ids), "topics": found.topics}


@router.post("/{topic_id}/backfill", response_model=topic_schemas.BackfillResult)
def apply_backfill(
    topic_id: int,
    payload: topic_schemas.BackfillRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Adds the older mail to a group and files the picked topics under it."""
    try:
        done = topic_backfill.apply(db, user.id, topic_id, payload.topic_ids)
    except topic_backfill.BackfillError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"mail_count": done["mails"], "topic_count": done["topics"]}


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


@router.get("/{topic_id}", response_model=topic_schemas.TopicDetail)
def get_topic_detail(
    topic_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return one topic plus supporting evidence."""
    service = TopicService(db)
    try:
        return service.get_topic_detail(user.id, topic_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/", response_model=topic_schemas.TopicSummary, status_code=status.HTTP_201_CREATED)
def create_topic(
    payload: topic_schemas.TopicCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Create one manual tracked topic."""
    service = TopicService(db)
    try:
        topic = service.create_topic(
            user_id=user.id,
            title=payload.title,
            summary=payload.summary,
            marker_keywords=payload.marker_keywords,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return service.serialize_topic_summary(topic)


@router.patch("/{topic_id}", response_model=topic_schemas.TopicSummary)
def update_topic(
    topic_id: int,
    payload: topic_schemas.TopicUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Update one tracked topic."""
    service = TopicService(db)
    try:
        topic = service.update_topic(
            user_id=user.id,
            topic_id=topic_id,
            title=payload.title if payload.includes("title") else TOPIC_UPDATE_UNSET,
            summary=payload.summary if payload.includes("summary") else TOPIC_UPDATE_UNSET,
            marker_keywords=payload.marker_keywords if payload.includes("marker_keywords") else TOPIC_UPDATE_UNSET,
            status=payload.status if payload.includes("status") else TOPIC_UPDATE_UNSET,
            pinned=payload.pinned if payload.includes("pinned") else TOPIC_UPDATE_UNSET,
            snoozed_until=payload.snoozed_until if payload.includes("snoozed_until") else TOPIC_UPDATE_UNSET,
            parent_id=payload.parent_id if payload.includes("parent_id") else TOPIC_UPDATE_UNSET,
        )
    except ValueError as exc:
        message = str(exc)
        status_code = status.HTTP_404_NOT_FOUND if "not found" in message else status.HTTP_422_UNPROCESSABLE_ENTITY
        raise HTTPException(status_code=status_code, detail=message) from exc
    return service.serialize_topic_summary(topic)


@router.delete("/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(
    topic_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Delete a tracked topic owned by the authenticated user."""
    service = TopicService(db)
    if not service.delete_topic(user_id=user.id, topic_id=topic_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
