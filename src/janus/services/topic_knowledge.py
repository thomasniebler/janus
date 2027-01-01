"""Topics and the lasting knowledge they are linked to, as the Topics page shows them.

A topic is something going on and ends; a concept, a person or a place stays. Both have a
wiki page. A topic links to any number of entities and an entity to any number of topics
(``TopicKnowledge``). An entity the user linked or created is ``kept``: it stays when its topic is
finished or deleted, and when no source mentions it any more.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import models
from janus.services import knowledge_graph, knowledge_groups, knowledge_provenance, wiki_hierarchy, wiki_service
from janus.services.topic_links import TopicLinkError

#: Entities offered for linking on a topic's page, the ones its mail mentions most.
MAX_SUGGESTED = 5
MAX_NAME_CHARS = 200


class EntryInUseError(ValueError):
    """An entity that sources still mention: it would come back by itself."""


def _topic(db: Session, user_id: int, topic_id: int) -> models.TrackedTopic:
    topic = db.get(models.TrackedTopic, topic_id)
    if topic is None or topic.user_id != user_id:
        raise TopicLinkError("topic not found")
    return topic


def _entity(db: Session, user_id: int, entity_id: int) -> models.KnowledgeEntity:
    entity = db.get(models.KnowledgeEntity, entity_id)
    if entity is None or entity.user_id != user_id:
        raise TopicLinkError("knowledge entry not found")
    return entity


def _links(db: Session, user_id: int) -> list[tuple[int, int]]:
    link = models.TopicKnowledge
    statement = select(link.topic_id, link.entity_id).where(link.user_id == user_id).order_by(link.id)
    return list(db.execute(statement).tuples())


def _in_use(db: Session, user_id: int) -> set[int]:
    """The entities a source mentions or relates to another one; deleted, they would come back."""
    mention, relation = models.KnowledgeMention, models.KnowledgeRelation
    columns = ((mention, mention.entity_id), (relation, relation.subject_id), (relation, relation.object_id))
    return {
        entity_id
        for model, column in columns
        for entity_id in db.scalars(select(column).where(model.user_id == user_id).distinct())
    }


def overview(db: Session, user_id: int) -> dict[str, Any]:
    """Every topic and every knowledge entry with a page, a link or a group, each with what the lists show.

    A page whose subject is gone but that the user edited is an entry of type ``page``.
    """
    pages = {
        (page.subject_type, page.subject_id or -page.id): (page, n) for page, n in wiki_service.list_pages(db, user_id)
    }
    linked: dict[int, list[int]] = defaultdict(list)
    topics_of: dict[int, list[int]] = defaultdict(list)
    for topic_id, entity_id in _links(db, user_id):
        linked[topic_id].append(entity_id)
        topics_of[entity_id].append(topic_id)
    in_use = _in_use(db, user_id)
    topic, entity = models.TrackedTopic, models.KnowledgeEntity
    topics = db.scalars(
        select(topic)
        .where(topic.user_id == user_id)
        .order_by(topic.pinned.desc(), topic.last_seen_at.desc(), topic.id.desc())
    ).all()
    entities = db.scalars(select(entity).where(entity.user_id == user_id).order_by(entity.name, entity.id)).all()

    def page_fields(subject_type: str, key: int) -> dict[str, Any]:
        page, pending = pages.get((subject_type, key), (None, 0))
        return {
            "page_id": page.id if page else None,
            "written": bool(page and page.body),
            "pending_proposals": pending,
        }

    knowledge = [
        {
            "id": row.id,
            "title": row.name,
            "type": row.entity_type,
            "topic_ids": topics_of[row.id],
            "can_delete": row.id not in in_use,
            "group_id": row.group_id,
            "put_away": row.put_away,
            "updated_at": _updated(pages.get((wiki_service.ENTITY, row.id)), row.updated_at),
            **page_fields(wiki_service.ENTITY, row.id),
        }
        for row in entities
        if row.kept or row.put_away or row.group_id is not None or (wiki_service.ENTITY, row.id) in pages
    ]
    known = {(wiki_service.TOPIC, row.id) for row in topics} | {(wiki_service.ENTITY, row.id) for row in entities}
    knowledge += [
        {
            "id": None,
            "title": page.title,
            "type": "page",
            "topic_ids": [],
            "can_delete": False,
            "group_id": None,
            "put_away": False,
            "updated_at": page.updated_at,
            "page_id": page.id,
            "written": bool(page.body),
            "pending_proposals": pending,
        }
        for key, (page, pending) in pages.items()
        if key not in known
    ]
    return {
        "topics": [
            {
                "id": row.id,
                "title": row.title,
                "status": row.status,
                "pinned": row.pinned,
                "is_group": bool(row.is_group),
                "parent_id": row.parent_id,
                "knowledge_ids": linked[row.id],
                "last_seen_at": row.last_seen_at,
                **page_fields(wiki_service.TOPIC, row.id),
            }
            for row in topics
        ],
        "knowledge": knowledge,
        "groups": [{"id": row.id, "name": row.name} for row in knowledge_groups.list_groups(db, user_id)],
        "group_suggestions": knowledge_groups.open_suggestions(db, user_id),
    }


def _updated(found: tuple[models.WikiPage, int] | None, fallback: Any) -> Any:
    return found[0].updated_at if found else fallback


def suggested(db: Session, user_id: int, topic_id: int) -> list[dict[str, Any]]:
    """Entities the topic's own sources mention most and that are not linked to it yet."""
    _topic(db, user_id, topic_id)
    linked = {entity_id for linked_topic, entity_id in _links(db, user_id) if linked_topic == topic_id}
    weights = knowledge_provenance.topic_entity_weights(db, user_id, [topic_id])
    ranked = sorted(weights.items(), key=lambda item: (-item[1], item[0][1]))
    ids = [entity_id for (_, entity_id), _ in ranked if entity_id not in linked][:MAX_SUGGESTED]
    rows = {row.id: row for row in db.scalars(select(models.KnowledgeEntity).where(models.KnowledgeEntity.id.in_(ids)))}
    return [{"id": key, "title": rows[key].name, "type": rows[key].entity_type} for key in ids if key in rows]


def link(db: Session, user_id: int, topic_id: int, entity_id: int) -> None:
    """Links an entity to a topic and gives it a page. Commits."""
    topic, entity = _topic(db, user_id, topic_id), _entity(db, user_id, entity_id)
    wiki_hierarchy.link_entity(db, user_id, topic.id, entity)
    wiki_service.create_page(db, user_id, wiki_service.ENTITY, entity.id)
    db.commit()


def unlink(db: Session, user_id: int, topic_id: int, entity_id: int) -> None:
    """Takes an entity out of a topic; both stay. Commits."""
    topic, entity = _topic(db, user_id, topic_id), _entity(db, user_id, entity_id)
    row = models.TopicKnowledge
    db.query(row).filter(row.topic_id == topic.id, row.entity_id == entity.id).delete()
    page = wiki_service.page_for(db, user_id, wiki_service.ENTITY, entity.id)
    topic_page = wiki_service.page_for(db, user_id, wiki_service.TOPIC, topic.id)
    if page is not None and topic_page is not None and page.parent_id == topic_page.id:
        page.parent_id = None
    db.commit()


def create_concept(db: Session, user_id: int, name: str, topic_id: int | None = None) -> models.KnowledgeEntity:
    """A concept with a page, linked to ``topic_id`` if given; one that exists by this name is taken. Commits."""
    cleaned = " ".join(name.split())
    if not knowledge_graph.normalize_name(cleaned) or len(cleaned) > MAX_NAME_CHARS:
        raise ValueError(f"A concept needs a name of up to {MAX_NAME_CHARS} characters with a letter or digit")
    topic = _topic(db, user_id, topic_id) if topic_id is not None else None
    row = models.KnowledgeEntity
    same_name = (row.user_id == user_id, row.normalized_name == knowledge_graph.normalize_name(cleaned))
    entity = db.scalars(select(row).where(*same_name).order_by(row.id)).first()
    if entity is None:
        kind = models.KnowledgeEntityType.CONCEPT.value
        resolver = knowledge_graph.EntityResolver(db, user_id)
        entity = resolver.resolve(cleaned, kind, [], None, knowledge_graph.ApplyResult())
    entity.kept, entity.put_away = True, False
    wiki_service.create_page(db, user_id, wiki_service.ENTITY, entity.id)
    if topic is not None:
        wiki_hierarchy.link_entity(db, user_id, topic.id, entity)
    db.commit()
    return entity


def delete_entry(db: Session, user_id: int, entity_id: int) -> None:
    """Deletes an entity that no source mentions, with its page and links. Commits."""
    entity = _entity(db, user_id, entity_id)
    if entity.id in _in_use(db, user_id):
        raise EntryInUseError("Your sources still mention this, so it would come back")
    page = wiki_service.page_for(db, user_id, wiki_service.ENTITY, entity.id)
    if page is not None:
        wiki_service.delete_page(db, page)
    knowledge_graph.delete_entity(db, entity.id)
    db.commit()
