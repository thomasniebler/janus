"""One search over what Janus has stored for a user: memory, finished work, knowledge, mail, WhatsApp, topics, tasks.

The ``find`` tool and the search field of the web app both ask here. Every source is asked with the same words,
one after the other within a time budget; a source that fails or is not reached in time is named in
``not_searched`` instead of being left out silently. Hits are merged so that the best hit of every source comes
first, then the hits that hold the most of the query's words.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from janus import models
from janus.services import chat_episodes, knowledge_retrieval, search_terms, stored_mail_search
from janus.services.local_planner_service import LocalPlannerService
from janus.services.memory_service import MemoryService
from janus.services.topic_service import TopicService

DEFAULT_LIMIT = 12
MAX_LIMIT = 40
PER_SOURCE = 6
BUDGET_SECONDS = 8.0
SNIPPET = 240
# What a source that cannot answer raises: the database, or a provider an index asks (embeddings).
_UNAVAILABLE = (SQLAlchemyError, OSError, RuntimeError, ValueError)


@dataclass(frozen=True, slots=True)
class Hit:
    """One thing found. ``id`` is what the source's own tools and pages open it with."""

    source: str
    id: int | str
    title: str
    snippet: str = ""
    when: str | None = None


def _clip(text: str | None) -> str:
    return " ".join((text or "").split())[:SNIPPET]


def _day(value: datetime | None) -> str | None:
    return value.date().isoformat() if value else None


def _memory(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    rows = MemoryService(db).list_facts(user_id, query=query, limit=limit, touch_accessed=False)
    return [Hit("memory", row.id, _clip(row.summary), _clip(row.detail), _day(row.updated_at)) for row in rows]


def _history(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    rows = chat_episodes.search(db, user_id, query)[:limit]
    return [
        Hit("history", line["memory_id"], _clip(line["title"]), _clip(line["result"]), line["date"])
        for line in map(chat_episodes.describe, rows)
    ]


def _knowledge(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    hits = knowledge_retrieval.search(db, user_id, query, limit=limit).hits
    return [
        Hit(
            "knowledge",
            hit.chunk_id,
            _clip(str(hit.source.get("title") or hit.source.get("type") or "Passage")),
            _clip(hit.text),
            str(hit.source["date"])[:10] if hit.source.get("date") else None,
        )
        for hit in hits
    ]


def _mail(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    rows = stored_mail_search.search(db, user_id, query, limit=limit)
    return [
        Hit(
            "mail",
            row.id,
            _clip(row.subject) or "(no subject)",
            _clip(f"{row.sender}: {row.body or row.snippet or ''}"),
            _day(row.received_at),
        )
        for row in rows
    ]


def _whatsapp(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    message, conversation = models.WhatsAppMessage, models.WhatsAppConversation
    enabled = (
        db.query(models.WhatsAppAccount.id)
        .filter(models.WhatsAppAccount.user_id == user_id, models.WhatsAppAccount.is_enabled.is_(True))
        .scalar_subquery()
    )
    words = or_(
        *(
            column.ilike(pattern, escape="\\")
            for term in search_terms.terms(query)
            for pattern in search_terms.like_patterns(term)
            for column in (message.body, message.sender_display_name)
        )
    )
    rows = (
        db.query(message, conversation.title)
        .join(conversation, conversation.id == message.whatsapp_conversation_id)
        .filter(message.user_id == user_id, conversation.user_id == user_id)
        .filter(conversation.whatsapp_account_id.in_(enabled), words)
        .order_by(message.provider_timestamp.desc())
        .limit(limit)
        .all()
    )
    return [
        Hit(
            "whatsapp", row.id, _clip(title) or "WhatsApp", _clip(row.body or row.snippet), _day(row.provider_timestamp)
        )
        for row, title in rows
    ]


def _topics(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    service = TopicService(db)
    found: dict[int, dict[str, Any]] = {}
    for term in search_terms.terms(query):
        for topic in service.list_topics(user_id, query=term, limit=limit):
            found.setdefault(topic["id"], topic)
    return [Hit("topics", topic["id"], _clip(topic["title"]), _clip(topic.get("summary"))) for topic in found.values()]


def _tasks(db: Session, user_id: int, query: str, limit: int) -> list[Hit]:
    terms = search_terms.terms(query)
    tasks = LocalPlannerService(db).list_tasks(user_id, include_completed=True)
    return [
        Hit(
            "tasks",
            task["id"],
            _clip(task["title"]),
            _clip(task.get("description")),
            str(task["due_at"])[:10] if task.get("due_at") else None,
        )
        for task in tasks
        if any(search_terms.matches(term, f"{task['title']} {task.get('description') or ''}") for term in terms)
    ][:limit]


Source = Callable[[Session, int, str, int], list[Hit]]
#: Every source by name, cheapest first; the two that may ask an embedding provider come last.
SOURCES: dict[str, Source] = {
    "mail": _mail,
    "history": _history,
    "tasks": _tasks,
    "topics": _topics,
    "whatsapp": _whatsapp,
    "memory": _memory,
    "knowledge": _knowledge,
}


def _words_held(hit: Hit, terms: list[str]) -> int:
    return sum(search_terms.matches(term, f"{hit.title} {hit.snippet}") for term in terms)


def merge(found: dict[str, list[Hit]], query: str, limit: int) -> list[Hit]:
    """The best hit of every source first, then the rest by how many of the words they hold.

    Within one source the source's own order is kept.
    """
    terms = search_terms.terms(query)
    heads = [hits[0] for hits in found.values() if hits]
    rest = [(-_words_held(hit, terms), rank, hit) for hits in found.values() for rank, hit in enumerate(hits[1:], 1)]
    rest.sort(key=lambda scored: scored[:2])
    return [*heads, *(hit for _score, _rank, hit in rest)][:limit]


def find(
    db: Session,
    user_id: int,
    query: str,
    sources: Iterable[str] | None = None,
    *,
    limit: int = DEFAULT_LIMIT,
    budget: float = BUDGET_SECONDS,
    catalog: dict[str, Source] | None = None,
) -> dict[str, Any]:
    """Ask ``sources`` (all by default) for ``query`` and merge what they find.

    Returns ``hits`` (dicts of :class:`Hit`), ``searched`` and ``not_searched`` (source and reason).
    """
    catalog = SOURCES if catalog is None else catalog
    wanted = list(dict.fromkeys(sources)) if sources is not None else list(catalog)
    unknown = sorted(set(wanted) - set(catalog))
    if unknown:
        raise ValueError(f"unknown sources: {', '.join(unknown)}; known: {', '.join(catalog)}")
    if not search_terms.terms(query):
        raise ValueError("query needs at least one word")
    limit = max(1, min(limit, MAX_LIMIT))
    started = time.monotonic()
    found: dict[str, list[Hit]] = {}
    not_searched: list[dict[str, str]] = []
    for name in (name for name in catalog if name in wanted):
        if time.monotonic() - started > budget:
            not_searched.append({"source": name, "reason": "out of time"})
            continue
        try:
            found[name] = catalog[name](db, user_id, query, PER_SOURCE)
        except _UNAVAILABLE as exc:
            db.rollback()
            not_searched.append({"source": name, "reason": f"failed ({type(exc).__name__})"})
    return {
        "hits": [asdict(hit) for hit in merge(found, query, limit)],
        "searched": list(found),
        "not_searched": not_searched,
    }


__all__ = ["BUDGET_SECONDS", "DEFAULT_LIMIT", "SOURCES", "Hit", "find", "merge"]
