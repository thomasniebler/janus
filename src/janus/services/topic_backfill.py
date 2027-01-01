"""Sorts stored mail and existing topics into one group topic, on the user's request and after a preview.

New mail is filed as it arrives (``topic_markers``); this looks back. :func:`preview` changes nothing, and
:func:`apply` does what a preview taken at that moment would show, for the topics the user picked. Doing it again
finds only what is new, because mail that is in a group and topics that sit under another one are left out.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import event_logger, models
from janus.services import topic_markers, topic_text, wiki_hierarchy, wiki_service
from janus.services.topic_service import TopicService


class BackfillError(ValueError):
    """There is no such open group with marker keywords."""


@dataclass(frozen=True)
class FoundTopic:
    """A topic that fits the group, and how many of its mails do."""

    id: int
    title: str
    status: models.TopicStatus
    mail_count: int
    matching_mail_count: int


@dataclass
class Backfill:
    """What would go to the group."""

    topics: list[FoundTopic] = field(default_factory=list)
    #: Oldest first.
    mail_ids: list[int] = field(default_factory=list)


def _group(db: Session, user_id: int, topic_id: int) -> models.TrackedTopic:
    group = db.get(models.TrackedTopic, topic_id)
    if group is None or group.user_id != user_id or not group.is_group:
        raise BackfillError("group not found")
    if not group.marker_keywords or group.status in topic_markers.CLOSED:
        raise BackfillError("only an open group with marker keywords can look for older mail")
    return group


def preview(db: Session, user_id: int, topic_id: int) -> Backfill:
    """The stored mail and the top-level topics that belong in the group; changes nothing."""
    group = _group(db, user_id, topic_id)
    service = TopicService(db)
    preference = service.get_or_create_preference(user_id)
    if not preference.enabled:
        return Backfill()
    scope = [
        priority
        for priority in models.Priority
        if TopicService._priority_in_scope(priority, preference.extraction_scope)  # noqa: SLF001 - the capture rule
    ]
    matcher = topic_markers.GroupMatcher(db, user_id)
    matching = _matching_mail(db, user_id, group, matcher, scope)
    evidence, topic = models.TopicEvidence, models.TrackedTopic
    in_a_group = set(
        db.scalars(
            select(evidence.source_id)
            .join(topic, topic.id == evidence.topic_id)
            .where(
                topic.user_id == user_id,
                topic.is_group.is_(True),
                evidence.source_type == models.TopicEvidenceSource.EMAIL,
            )
        )
    )
    return Backfill(
        topics=_matching_topics(db, user_id, group, matcher, set(matching)),
        mail_ids=[mail_id for mail_id in matching if mail_id not in in_a_group],
    )


def _matching_mail(
    db: Session,
    user_id: int,
    group: models.TrackedTopic,
    matcher: topic_markers.GroupMatcher,
    scope: list[models.Priority],
) -> list[int]:
    """Ids of the user's classified mail in ``scope`` that fits this group best, oldest first."""
    from janus.mail.processor import PENDING_TRIGGER_PROCESSING_REASON  # lazy: the processor imports the services

    mail, account = models.EmailRecord, models.EmailAccount
    rows = db.execute(
        select(mail.id, mail.sender, mail.subject, mail.snippet, mail.body)
        .join(account, account.id == mail.account_id)
        .where(
            account.user_id == user_id,
            mail.priority.in_(scope),
            mail.reasoning.is_distinct_from(PENDING_TRIGGER_PROCESSING_REASON),
        )
        .order_by(mail.received_at, mail.id)
        .execution_options(yield_per=500)
    )
    return [row.id for row in rows if matcher.best(row.sender, row.subject, row.snippet, row.body) is group]


def _topics_above(db: Session, user_id: int, group: models.TrackedTopic) -> set[int]:
    """Topics above the group in the topic tree or, through its wiki page, in the page tree."""
    above = wiki_hierarchy.topic_ancestor_ids(db, group)
    page = wiki_service.page_for(db, user_id, wiki_service.TOPIC, group.id)
    pages = wiki_hierarchy.ancestors(db, page) if page is not None else []
    return above | {row.subject_id for row in pages if row.subject_type == wiki_service.TOPIC and row.subject_id}


def _matching_topics(
    db: Session, user_id: int, group: models.TrackedTopic, matcher: topic_markers.GroupMatcher, matching: set[int]
) -> list[FoundTopic]:
    """Topics filed nowhere yet whose title fits this group, or else more than half of whose mail does."""
    topic, evidence, page = models.TrackedTopic, models.TopicEvidence, models.WikiPage
    filed_pages = select(page.subject_id).where(
        page.user_id == user_id,
        page.subject_type == wiki_service.TOPIC,
        page.subject_id.is_not(None),
        page.parent_id.is_not(None),
    )
    topics = db.scalars(
        select(topic)
        .where(
            topic.user_id == user_id,
            topic.is_group.is_(False),
            topic.parent_id.is_(None),
            topic.status != models.TopicStatus.IGNORED,
            topic.id.not_in(filed_pages),
            topic.id.not_in(_topics_above(db, user_id, group)),
        )
        .order_by(topic.last_seen_at.desc(), topic.id.desc())
    ).all()
    mails: dict[int, set[int]] = defaultdict(set)
    for topic_id, mail_id in db.execute(
        select(evidence.topic_id, evidence.source_id)
        .join(topic, topic.id == evidence.topic_id)
        .where(topic.user_id == user_id, evidence.source_type == models.TopicEvidenceSource.EMAIL)
    ):
        mails[topic_id].add(mail_id)
    found = []
    for row in topics:
        by_title = matcher.best(None, row.title)
        hits = len(mails[row.id] & matching)
        if by_title is group or (by_title is None and hits * 2 > len(mails[row.id])):
            found.append(FoundTopic(row.id, row.title, row.status, len(mails[row.id]), hits))
    return found


def apply(db: Session, user_id: int, topic_id: int, topic_ids: list[int]) -> Counter[str]:
    """Adds the older mail to the group and files the picked topics under it; returns how many of each. Commits.

    A topic that no longer fits by now is skipped. Statuses, confirmations and dates stay as they are.
    """
    found = preview(db, user_id, topic_id)
    done: Counter[str] = Counter(mails=0, topics=0)
    for mail_id in found.mail_ids:
        mail = db.get_one(models.EmailRecord, mail_id)
        db.add(
            models.TopicEvidence(
                topic_id=topic_id,
                source_type=models.TopicEvidenceSource.EMAIL,
                source_id=mail.id,
                excerpt=topic_text.clean_text(mail.snippet or mail.body),
                evidence_role=models.TopicEvidenceRole.TRIGGER,
            )
        )
        done["mails"] += 1
    filed = []
    for found_topic in found.topics:
        if found_topic.id not in topic_ids:
            continue
        topic = db.get(models.TrackedTopic, found_topic.id)
        assert topic is not None
        confirmed = topic.user_confirmed
        wiki_hierarchy.set_topic_parent(db, user_id, topic, topic_id)
        topic.user_confirmed = confirmed
        filed.append(topic.id)
    done["topics"] = len(filed)
    db.commit()
    event_logger.log(
        models.EventType.INFO,
        "TopicBackfill",
        f"Added {done['mails']} older mails and {done['topics']} topics to a group.",
        {"group_id": topic_id, "topic_ids": filed, "mail_count": done["mails"]},
        user_id=user_id,
    )
    return done
