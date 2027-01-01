"""What belongs to a topic: threads, tasks, automations and artifacts, and the mail and events about it.

A thread, a task, an automation and an artifact each have one topic at most (``topic_id`` on their row), set by
the user or by Janus. A run has no topic of its own: it takes that of its automation, else that of its chat
(:func:`topic_of_run`).
Mail belongs to a topic as its evidence, and an event through the mail or the topic it was made from.
"""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from janus import models
from janus.services import task_backends
from janus.services.chat_threads import ChatThreadError, ChatThreadService, check_topic

LinkKind = Literal["thread", "task", "automation", "artifact"]

#: How many of each kind the topic page lists, newest first.
MAX_LISTED = 50
MAX_MENTIONS = 20


class TopicLinkError(ValueError):
    """The topic, or what should belong to it, is not there or not the user's."""


def _ref(topic: models.TrackedTopic | None, user_id: int) -> dict[str, Any] | None:
    return None if topic is None or topic.user_id != user_id else {"id": topic.id, "title": topic.title}


def _item(db: Session, user_id: int, kind: LinkKind, item_id: int) -> Any:
    model: Any = {
        "thread": models.Conversation,
        "task": models.PlannerTask,
        "automation": models.TriggerDefinition,
        "artifact": models.Artifact,
    }[kind]
    query = db.query(model).filter(model.id == item_id, model.user_id == user_id)
    if kind == "thread":
        query = query.filter(models.Conversation.is_main.is_(False))
    item = query.first()
    if item is None:
        raise TopicLinkError(f"there is no {kind} with the id {item_id}")
    return item


def set_topic(db: Session, user_id: int, kind: LinkKind, item_id: int, topic_id: int | None) -> dict[str, Any] | None:
    """Put one of the user's items under a topic (``None`` takes it out); returns the topic's id and title."""
    item = _item(db, user_id, kind, item_id)
    try:
        check_topic(db, user_id, topic_id)
    except ChatThreadError as error:
        raise TopicLinkError(str(error)) from error
    item.topic_id = topic_id
    flag_modified(item, "updated_at")  # filing is no work on it: keep the date
    db.commit()
    db.refresh(item)
    return _ref(item.topic, user_id)


def detach_topic(db: Session, topic_id: int) -> None:
    """Before a topic is deleted: free what belongs to it or was suggested for it, drop its notes (no commit)."""
    db.query(models.TopicNote).filter(models.TopicNote.topic_id == topic_id).delete(synchronize_session="fetch")
    db.query(models.TopicKnowledge).filter(models.TopicKnowledge.topic_id == topic_id).delete()
    for column in (
        models.Conversation.topic_id,
        models.PlannerTask.topic_id,
        models.TriggerDefinition.topic_id,
        models.Artifact.topic_id,
        models.TopicSuggestion.topic_id,
        models.PlannerSuggestion.source_topic_id,
    ):
        values: dict[Any, Any] = {column: None}
        if hasattr(column.class_, "updated_at"):
            values[column.class_.updated_at] = column.class_.updated_at
        db.query(column.class_).filter(column == topic_id).update(values, synchronize_session="fetch")


def topic_of_run(
    db: Session, user_id: int, *, definition_id: int | None, conversation_id: int | None
) -> dict[str, Any] | None:
    """The topic of a run's automation, else the topic of the chat it belongs to."""
    sources: list[tuple[Any, int | None]] = [
        (models.TriggerDefinition, definition_id),
        (models.Conversation, conversation_id),
    ]
    for model, row_id in sources:
        if row_id is None:
            continue
        row = db.query(model).filter(model.id == row_id, model.user_id == user_id).first()
        if row is not None and (topic := _ref(row.topic, user_id)) is not None:
            return topic
    return None


def contents(db: Session, user_id: int, topic_id: int) -> dict[str, Any]:
    """Everything that belongs to one of the user's topics."""
    topic = models.TrackedTopic
    if db.query(topic.id).filter(topic.id == topic_id, topic.user_id == user_id).first() is None:
        raise TopicLinkError("topic not found")
    mentions, mention_count = _mentions(db, user_id, topic_id)
    return {
        "subtopics": _subtopics(db, user_id, topic_id),
        "threads": _threads(db, user_id, topic_id),
        "tasks": _tasks(db, user_id, topic_id),
        "automations": _automations(db, user_id, topic_id),
        "mentions": mentions,
        "mention_count": mention_count,
    }


def _subtopics(db: Session, user_id: int, topic_id: int) -> list[dict[str, Any]]:
    """The topics filed directly under a topic, the one last heard of first; ignored ones are left out."""
    topic = models.TrackedTopic
    rows = (
        db.query(topic)
        .filter(topic.user_id == user_id, topic.parent_id == topic_id, topic.status != models.TopicStatus.IGNORED)
        .order_by(topic.last_seen_at.desc(), topic.id.desc())
        .limit(MAX_LISTED)
    )
    return [{"id": row.id, "title": row.title, "status": row.status} for row in rows]


def _threads(db: Session, user_id: int, topic_id: int) -> list[dict[str, Any]]:
    chat = models.Conversation
    rows = (
        db.query(chat)
        .filter(chat.user_id == user_id, chat.topic_id == topic_id)
        .order_by(chat.done_at.is_not(None), chat.updated_at.desc(), chat.id.desc())
        .limit(MAX_LISTED)
        .all()
    )
    statuses = ChatThreadService(db).statuses(user_id, rows)
    result = []
    for row in rows:
        steps = (row.work_steps or {}).get("steps") or []
        result.append(
            {
                "id": row.id,
                "title": row.title,
                "state": statuses[row.id].state,
                "step": min(row.work_steps["done"] + 1, len(steps)) if steps else None,
                "step_count": len(steps) or None,
                "preview": statuses[row.id].preview,
                "updated_at": row.updated_at,
            }
        )
    return result


def _tasks(db: Session, user_id: int, topic_id: int) -> list[dict[str, Any]]:
    task = models.PlannerTask
    done = task.status == models.TaskStatus.DONE
    rows = (
        task_backends.visible_tasks(db, user_id)
        .filter(task.topic_id == topic_id)
        .order_by(done, task.due_at.is_(None), task.due_at, task.id.desc())
        .limit(MAX_LISTED)
    )
    return [
        {"id": row.id, "title": row.title, "done": row.status == models.TaskStatus.DONE, "due_at": row.due_at}
        for row in rows
    ]


def _automations(db: Session, user_id: int, topic_id: int) -> list[models.TriggerDefinition]:
    definition = models.TriggerDefinition
    approved = definition.proposal_status == models.TriggerProposalStatus.APPROVED.value
    return (
        db.query(definition)
        .filter(
            definition.user_id == user_id,
            definition.topic_id == topic_id,
            or_(definition.proposal_status.is_(None), approved),
        )
        .order_by(definition.enabled.desc(), definition.name)
        .limit(MAX_LISTED)
        .all()
    )


def _mentions(db: Session, user_id: int, topic_id: int) -> tuple[list[dict[str, Any]], int]:
    """The newest mails and events about a topic, and how many there are."""
    evidence, mail, account = models.TopicEvidence, models.EmailRecord, models.EmailAccount
    link, event = models.PlannerLink, models.PlannerEvent
    mail_ids = select(evidence.source_id).where(
        evidence.topic_id == topic_id, evidence.source_type == models.TopicEvidenceSource.EMAIL
    )
    mails = (
        select(mail.id, mail.subject, mail.received_at)
        .join(account, account.id == mail.account_id)
        .where(account.user_id == user_id, mail.id.in_(mail_ids))
    )
    event_ids = select(link.planner_event_id).where(
        link.user_id == user_id,
        link.planner_event_id.is_not(None),
        or_(
            (link.source_type == models.PlannerLinkSource.TOPIC) & (link.source_id == topic_id),
            (link.source_type == models.PlannerLinkSource.EMAIL) & link.source_id.in_(mail_ids),
        ),
    )
    events = select(event.id, event.title, event.start_time, event.all_day).where(
        event.user_id == user_id, event.id.in_(event_ids)
    )
    rows: list[dict[str, Any]] = [
        {"kind": "email", "id": row_id, "title": subject or "(no subject)", "at": at}
        for row_id, subject, at in db.execute(mails.order_by(mail.received_at.desc()).limit(MAX_MENTIONS))
        if at is not None
    ]
    rows += [
        {"kind": "event", "id": row_id, "title": title, "at": at, "all_day": all_day}
        for row_id, title, at, all_day in db.execute(events.order_by(event.start_time.desc()).limit(MAX_MENTIONS))
    ]
    count = sum(db.scalar(select(func.count()).select_from(query.subquery())) or 0 for query in (mails, events))
    return sorted(rows, key=lambda row: row["at"], reverse=True)[:MAX_MENTIONS], count
