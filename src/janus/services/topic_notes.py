"""Notes on a topic: what matters for this one subject and nowhere else.

"To Ruhpolding by car, not by bus" is no memory fact, because it says nothing outside that trip. It is a note on the
topic, and Janus reads it only when a chat is about the topic. The user writes notes on the topic page, Janus in a chat
(``add_topic_note``) and in the nightly memory review. A subject without a topic gets one as a candidate.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services import knowledge_index, topic_text
from janus.time_utils import utcnow

#: Notes of one topic a prompt or tool result carries, newest first, and the characters of one note.
NOTES_READ = 20
NOTE_CHARS = 1_000
#: Topics listed for the model to choose from, and the characters of a title it may give a new one.
TOPICS_OFFERED = 60
TITLE_CHARS = 120


class TopicNoteError(ValueError):
    """The note cannot be kept: its text is blank or too long, or there is no such topic or note."""


class TopicNoteNotFoundError(TopicNoteError):
    """The topic or the note is not there or not the user's."""


def _topics(db: Session, user_id: int) -> Any:
    """The user's topics that can hold a note: no groups, and none the user ignores."""
    topic = models.TrackedTopic
    return db.query(topic).filter(
        topic.user_id == user_id, topic.is_group.is_(False), topic.status != models.TopicStatus.IGNORED
    )


def offered_topics(db: Session, user_id: int) -> str:
    """The user's topics as ``[id] title`` lines for a prompt, escaped, the one last heard of first."""
    topic = models.TrackedTopic
    rows = _topics(db, user_id).order_by(topic.last_seen_at.desc(), topic.id.desc()).limit(TOPICS_OFFERED)
    lines = [f"[{row.id}] {' '.join(row.title.split())[:TITLE_CHARS]}" for row in rows]
    return html.escape("\n".join(lines) or "(none yet)", quote=False)


def find_or_create_topic(db: Session, user_id: int, target: object) -> models.TrackedTopic | None:
    """The topic a model named by id or title; an unknown title becomes a candidate topic (flushed, not committed).

    ``None`` when nothing usable was named, or the title is a group's or an ignored topic's.
    """
    if isinstance(target, bool) or not isinstance(target, (int, str)):
        return None
    topic = models.TrackedTopic
    if isinstance(target, int) or target.strip().strip("[]").isdecimal():
        topic_id = target if isinstance(target, int) else int(target.strip().strip("[]"))
        return _topics(db, user_id).filter(topic.id == topic_id).first()
    title = topic_text.clean_text(target)
    slug = topic_text.slugify(title)
    if title is None or slug is None or len(title) > TITLE_CHARS or prompt_injection.scan_text(title).suspected:
        return None
    if db.query(topic.id).filter(topic.user_id == user_id, topic.slug == slug).first() is not None:
        return _topics(db, user_id).filter(topic.slug == slug).first()
    now = utcnow()
    row = topic(
        user_id=user_id,
        slug=slug,
        title=title,
        status=models.TopicStatus.CANDIDATE,
        origin=models.TopicOrigin.AUTO,
        first_seen_at=now,
        last_seen_at=now,
    )
    db.add(row)
    db.flush()
    return row


def put(
    db: Session, topic: models.TrackedTopic, text: str | None, *, by_user: bool, said_at: datetime | None = None
) -> models.TopicNote:
    """Add a note to a topic, or return the one that says the same; flushes, does not commit.

    ``said_at`` is when it was true, now by default. The newer note wins, so a note the nightly review writes later
    must not look newer than what the user said since; saying the same again makes a note newer.
    """
    cleaned = _clean(text)
    when = (said_at or utcnow()).replace(tzinfo=None)
    note = models.TopicNote
    for row in db.query(note).filter(note.topic_id == topic.id):
        if row.text.casefold() == cleaned.casefold():
            row.updated_at = max(row.updated_at.replace(tzinfo=None), when)
            return row
    created = note(user_id=topic.user_id, topic_id=topic.id, text=cleaned, by_user=by_user, updated_at=when)
    db.add(created)
    db.flush()
    return created


def _clean(text: str | None) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise TopicNoteError("a note must not be blank")
    if len(cleaned) > NOTE_CHARS:
        raise TopicNoteError(f"a note has at most {NOTE_CHARS} characters")
    return cleaned


def embed_topic(db: Session, topic_id: int) -> None:
    """After the commit: make a topic that :func:`find_or_create_topic` may have created searchable."""
    knowledge_index.embed_owner(db, knowledge_index.TOPIC, topic_id)


def add(db: Session, user_id: int, topic_id: int, text: str, *, by_user: bool) -> models.TopicNote:
    """Add a note to one of the user's topics. Commits."""
    topic = _topics(db, user_id).filter(models.TrackedTopic.id == topic_id).first()
    if topic is None:
        raise TopicNoteNotFoundError("topic not found")
    row = put(db, topic, text, by_user=by_user)
    db.commit()
    db.refresh(row)
    return row


def _owned(db: Session, user_id: int, topic_id: int, note_id: int) -> models.TopicNote:
    note = models.TopicNote
    row = db.query(note).filter(note.id == note_id, note.topic_id == topic_id, note.user_id == user_id).first()
    if row is None:
        raise TopicNoteNotFoundError("note not found")
    return row


def edit(db: Session, user_id: int, topic_id: int, note_id: int, text: str) -> models.TopicNote:
    """Change what a note says; it is the user's own note from then on. Commits."""
    row = _owned(db, user_id, topic_id, note_id)
    row.text, row.by_user = _clean(text), True
    db.commit()
    db.refresh(row)
    return row


def delete(db: Session, user_id: int, topic_id: int, note_id: int) -> None:
    """Delete a note. Commits."""
    db.delete(_owned(db, user_id, topic_id, note_id))
    db.commit()


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete every note of a user who is being deleted (no commit)."""
    db.query(models.TopicNote).filter(models.TopicNote.user_id == user_id).delete(synchronize_session="fetch")


def notes_of(db: Session, user_id: int, topic_id: int, *, limit: int | None = None) -> list[models.TopicNote]:
    """A topic's notes, the newest first."""
    note = models.TopicNote
    query = db.query(note).filter(note.topic_id == topic_id, note.user_id == user_id)
    return query.order_by(note.updated_at.desc(), note.id.desc()).limit(limit).all()


def for_janus(db: Session, user_id: int, topic_id: int) -> list[dict[str, Any]]:
    """The newest notes as a tool returns them; one that looks like a prompt injection is left out."""
    return [
        {"id": row.id, "text": row.text, "date": row.updated_at.date().isoformat()}
        for row in notes_of(db, user_id, topic_id, limit=NOTES_READ)
        if not prompt_injection.scan_text(row.text).suspected
    ]
