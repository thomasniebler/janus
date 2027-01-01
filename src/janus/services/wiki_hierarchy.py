"""The topic and wiki page trees: parents, group topics, backlinks, and related pages.

Topics and wiki pages each have at most one parent and never form a cycle.
A topic page follows its topic: moving a topic moves its page, and moving a
topic page under another topic page moves the topic too. Any page can also
be filed under an entity page; its topic then has no parent topic.

A *group topic* (``TrackedTopic.is_group``) only gathers other topics and
pages, such as "ETO Explorer" above the pages about its parts. With marker
keywords it also gathers the mail they match (``topic_markers``).

A topic is also linked to any number of entities (``TopicKnowledge``), and an entity
to any number of topics: knowledge outlives the topics it came up in.

Backlinks are the pages whose text links here with ``[[Title]]`` or
``[[slug]]``. Spec: ``tech-spec/data-model-migrations.md`` (Knowledge and wiki).
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from janus import models, time_utils
from janus.services import knowledge_index, topic_text, wiki_service
from janus.services.knowledge_graph import normalize_name

#: ``[[target]]`` or ``[[target|label]]``, as the frontend renders them (``lib/wikiLinks.ts``).
_WIKI_LINK = re.compile(r"\[\[([^\[\]\n]+)\]\]")
#: Most page titles offered to synthesis as link targets.
MAX_RELATED = 20
#: Shortest title matched in passage text, so short names do not link every page.
MIN_MENTION_CHARS = 4


class HierarchyError(wiki_service.WikiError):
    """A move that would create a cycle, or a parent that does not exist for the user."""


# --- Trees -----------------------------------------------------------------------


def _chain(db: Session, model: type, start_id: int | None) -> list[int]:
    """Ids from ``start_id`` up to its root (``start_id`` first); the whole chain, however deep.

    Cycle checks rely on seeing every ancestor, so there is no depth limit; a loop (only possible through
    corrupt data) ends the walk where it closes.
    """
    chain: list[int] = []
    seen: set[int] = set()
    current = start_id
    while current is not None and current not in seen:
        chain.append(current)
        seen.add(current)
        current = db.scalar(select(model.parent_id).where(model.id == current))
    return chain


def topic_ancestor_ids(db: Session, topic: models.TrackedTopic) -> set[int]:
    """The ids of all topics above ``topic``."""
    return set(_chain(db, models.TrackedTopic, topic.parent_id)) - {topic.id}


def ancestors(db: Session, page: models.WikiPage) -> list[models.WikiPage]:
    """The pages above ``page``, root first."""
    ids = _chain(db, models.WikiPage, page.parent_id)
    rows = {row.id: row for row in db.scalars(select(models.WikiPage).where(models.WikiPage.id.in_(ids)))}
    return [rows[page_id] for page_id in reversed(ids) if page_id in rows]


def children(db: Session, page: models.WikiPage) -> list[models.WikiPage]:
    """The pages directly under ``page``, by title."""
    wiki = models.WikiPage
    return list(
        db.scalars(
            select(wiki).where(wiki.user_id == page.user_id, wiki.parent_id == page.id).order_by(wiki.title, wiki.id)
        ).all()
    )


def gathered(db: Session, page: models.WikiPage) -> list[models.WikiPage]:
    """What ``page`` can sum up: its subpages, and for a topic also the pages of the knowledge linked to it.

    A linked page above ``page`` is left out, so two pages never feed each other.
    """
    found = children(db, page)
    if page.subject_type != wiki_service.TOPIC or page.subject_id is None:
        return found
    wiki, link = models.WikiPage, models.TopicKnowledge
    above = {*_chain(db, wiki, page.parent_id), *(row.id for row in found), page.id}
    linked = db.scalars(
        select(wiki)
        .join(link, link.entity_id == wiki.subject_id)
        .where(wiki.user_id == page.user_id, wiki.subject_type == wiki_service.ENTITY, link.topic_id == page.subject_id)
        .order_by(wiki.title, wiki.id)
    ).all()
    return [*found, *(row for row in linked if row.id not in above)]


def _link_entity(db: Session, page: models.WikiPage, parent_id: int | None) -> None:
    """An entity page filed under a topic's page is also linked to that topic."""
    parent = db.get(models.WikiPage, parent_id) if parent_id is not None else None
    if page.subject_type != wiki_service.ENTITY or parent is None or parent.subject_type != wiki_service.TOPIC:
        return
    entity = db.get(models.KnowledgeEntity, page.subject_id) if page.subject_id is not None else None
    if entity is None or parent.subject_id is None:
        return
    link_entity(db, page.user_id, parent.subject_id, entity)


def link_entity(db: Session, user_id: int, topic_id: int, entity: models.KnowledgeEntity) -> None:
    """Links an entity to a topic, once; the user wants it, so it is kept from now on. Flushes."""
    link = models.TopicKnowledge
    if db.scalar(select(link.id).where(link.topic_id == topic_id, link.entity_id == entity.id)) is None:
        db.add(link(user_id=user_id, topic_id=topic_id, entity_id=entity.id))
    entity.kept, entity.put_away = True, False
    db.flush()


def _check_parent(db: Session, model: type, user_id: int, item_id: int, parent_id: int | None) -> None:
    if parent_id is None:
        return
    parent = db.get(model, parent_id)
    if parent is None or parent.user_id != user_id:
        raise HierarchyError("Parent not found")
    if item_id in _chain(db, model, parent_id):
        raise HierarchyError("A page or topic cannot be moved under itself or one of its subpages")


def _topic_page(db: Session, user_id: int, topic_id: int | None) -> models.WikiPage | None:
    return None if topic_id is None else wiki_service.page_for(db, user_id, wiki_service.TOPIC, topic_id)


def move_page(db: Session, user_id: int, page_id: int, parent_id: int | None) -> models.WikiPage:
    """Files a page under another page, or at the top level (``None``); a topic page moves its topic. Flushes."""
    page = wiki_service.get_page(db, user_id, page_id)
    _check_parent(db, models.WikiPage, user_id, page.id, parent_id)
    if page.subject_type == wiki_service.TOPIC and page.subject_id is not None:
        parent = db.get(models.WikiPage, parent_id) if parent_id is not None else None
        parent_topic = (
            parent.subject_id
            if parent is not None and parent.subject_type == wiki_service.TOPIC and parent.subject_id is not None
            else None
        )
        _check_parent(db, models.TrackedTopic, user_id, page.subject_id, parent_topic)
        topic = db.get(models.TrackedTopic, page.subject_id)
        if topic is not None:
            topic.parent_id = parent_topic
            topic.user_confirmed = True
    page.parent_id = parent_id
    _link_entity(db, page, parent_id)
    db.flush()
    return page


def set_topic_parent(
    db: Session, user_id: int, topic: models.TrackedTopic, parent_id: int | None | object, *, unset: object = None
) -> None:
    """Files a topic under another topic, or at the top level (``None``); its page follows. Flushes.

    Filing a topic is the user curating it, so it counts as confirmation, as any other topic edit does.
    ``parent_id is unset`` (a partial update without the field) changes nothing.
    """
    if unset is not None and parent_id is unset:
        return
    if parent_id is not None and not isinstance(parent_id, int):
        raise HierarchyError("Parent not found")
    _check_parent(db, models.TrackedTopic, user_id, topic.id, parent_id)
    page = _topic_page(db, user_id, topic.id)
    parent_page = _topic_page(db, user_id, parent_id)
    if page is not None and parent_page is not None and page.id in _chain(db, models.WikiPage, parent_page.id):
        raise HierarchyError("A page or topic cannot be moved under itself or one of its subpages")
    topic.parent_id = parent_id
    topic.user_confirmed = True
    if page is not None:
        page.parent_id = parent_page.id if parent_page is not None else None
    db.flush()


def sync_topic_pages(db: Session, user_id: int) -> int:
    """Files topic pages under their parent topic's page where that page now exists; returns how many. Flushes."""
    wiki, topic = models.WikiPage, models.TrackedTopic
    rows = db.execute(
        select(wiki, topic.parent_id)
        .join(topic, topic.id == wiki.subject_id)
        .where(wiki.user_id == user_id, wiki.subject_type == wiki_service.TOPIC, topic.parent_id.is_not(None))
    ).all()
    moved = 0
    for page, parent_topic_id in rows:
        parent_page = _topic_page(db, user_id, parent_topic_id)
        if parent_page is None or page.parent_id == parent_page.id:
            continue
        if page.id in _chain(db, wiki, parent_page.id):
            continue
        page.parent_id = parent_page.id
        moved += 1
    db.flush()
    return moved


def topic_tree_fields(topic: models.TrackedTopic) -> dict[str, Any]:
    """A topic's place in the tree, as topic API responses carry it."""
    parent = {"id": topic.parent.id, "title": topic.parent.title} if topic.parent is not None else None
    return {"parent_id": topic.parent_id, "parent": parent, "is_group": bool(topic.is_group)}


def detach_topic(db: Session, topic: models.TrackedTopic) -> None:
    """Before a topic is deleted: deletes its page and lifts its subtopics to its own parent.

    SQLite does not enforce ``SET NULL``. Pages under the topic's page stay.
    """
    db.execute(
        update(models.TrackedTopic).where(models.TrackedTopic.parent_id == topic.id).values(parent_id=topic.parent_id)
    )
    page = _topic_page(db, topic.user_id, topic.id)
    if page is not None:
        wiki_service.delete_page(db, page)


def relations(db: Session, page: models.WikiPage) -> dict[str, list[models.WikiPage]]:
    """A page's ``ancestors``, ``children``, and ``backlinks``, as the page detail carries them."""
    return {"ancestors": ancestors(db, page), "children": children(db, page), "backlinks": backlinks(db, page)}


# --- Group topics ----------------------------------------------------------------


def create_group(
    db: Session,
    user_id: int,
    title: str,
    child_ids: list[int],
    parent_id: int | None = None,
    marker_keywords: list[str] | None = None,
) -> models.WikiPage:
    """Creates a group topic with its page and files the pages ``child_ids`` under it. Flushes.

    New mail that matches one of ``marker_keywords`` goes to the group (``topic_markers``).
    """
    cleaned = topic_text.clean_text(title)
    slug = topic_text.slugify(cleaned) if cleaned else None
    if cleaned is None or slug is None:
        raise HierarchyError("A group needs a title with at least one letter or digit")
    topic = models.TrackedTopic
    if db.scalar(select(topic.id).where(topic.user_id == user_id, topic.slug == slug)) is not None:
        raise HierarchyError(f'A topic called "{cleaned}" already exists; move the pages under its page instead')
    pages = [wiki_service.get_page(db, user_id, page_id) for page_id in dict.fromkeys(child_ids)]
    _check_parent(db, models.WikiPage, user_id, item_id=0, parent_id=parent_id)  # a new page has no subpages
    now = time_utils.utcnow()
    group = models.TrackedTopic(
        user_id=user_id,
        slug=slug,
        title=cleaned,
        marker_keywords=topic_text.dump_marker_keywords(marker_keywords),
        status=models.TopicStatus.ACTIVE,
        user_confirmed=True,
        origin=models.TopicOrigin.MANUAL,
        is_group=True,
        first_seen_at=now,
        last_seen_at=now,
    )
    db.add(group)
    db.flush()
    page = wiki_service.create_page(db, user_id, wiki_service.TOPIC, group.id)
    move_page(db, user_id, page.id, parent_id)
    for child in pages:
        move_page(db, user_id, child.id, page.id)
    return page


def index_group(db: Session, page: models.WikiPage) -> None:
    """Makes a new group topic findable by topic search (``knowledge_index`` commits on its own)."""
    if page.subject_type == wiki_service.TOPIC and page.subject_id is not None:
        knowledge_index.embed_owner(db, knowledge_index.TOPIC, page.subject_id)


# --- Links -----------------------------------------------------------------------


def link_targets(body: str) -> set[str]:
    """The normalized targets of every ``[[…]]`` link in ``body``."""
    return {normalize_name(match.split("|", 1)[0]) for match in _WIKI_LINK.findall(body or "")} - {""}


def backlinks(db: Session, page: models.WikiPage) -> list[models.WikiPage]:
    """The user's other pages whose text links to ``page`` by title or slug, by title."""
    keys = {normalize_name(page.title), normalize_name(page.slug)} - {""}
    wiki = models.WikiPage
    candidates = db.scalars(
        select(wiki)
        .where(wiki.user_id == page.user_id, wiki.id != page.id, wiki.body.like("%[[%"))
        .order_by(wiki.title, wiki.id)
    ).all()
    return [row for row in candidates if keys & link_targets(row.body)]


def related_titles(db: Session, page: models.WikiPage, text: str) -> list[str]:
    """Pages synthesis may link from ``page``: its parent and subpages, then pages named in ``text``."""
    related: list[str] = []
    if page.parent_id is not None:
        parent = db.get(models.WikiPage, page.parent_id)
        if parent is not None:
            related.append(parent.title)
    related += [child.title for child in gathered(db, page)]
    haystack = f" {normalize_name(text)} "
    wiki = models.WikiPage
    for title in db.scalars(
        select(wiki.title).where(wiki.user_id == page.user_id, wiki.id != page.id).order_by(wiki.title)
    ).all():
        key = normalize_name(title)
        if len(key) >= MIN_MENTION_CHARS and f" {key} " in haystack:
            related.append(title)
    return list(dict.fromkeys(title for title in related if title != page.title))[:MAX_RELATED]
