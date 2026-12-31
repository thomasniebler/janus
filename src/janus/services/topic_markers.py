"""Which topics and which group a mail belongs to, by their marker keywords, and what may become a topic there.

An ordinary topic takes every mail that contains one of its keywords, even inside a longer word.

A group's keywords match whole words only: "AI" must not match every "mail". A mail goes to one group at most. Of
the groups that match, one above another matching group is dropped (the narrower group wins); then a keyword in the
sender or subject beats one in the text, more matching keywords beat fewer, a longer keyword beats a shorter one,
and the older group wins a tie.
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from janus import models
from janus.services import topic_text, wiki_hierarchy

#: A Jira-style ticket key, such as ``CCS-1234``.
_TICKET_KEY = re.compile(r"(?<![\w-])[A-Z][A-Z0-9]+-\d+(?![\w-])")
#: Groups in these states take no mail: the user is done with them.
CLOSED = (models.TopicStatus.RESOLVED, models.TopicStatus.IGNORED)


def match_topics(db: Session, user_id: int, email: models.EmailRecord) -> list[models.TrackedTopic]:
    """The user's own topics, groups aside, with a marker keyword anywhere in the mail."""
    topic = models.TrackedTopic
    topics = (
        db.query(topic)
        .filter(
            topic.user_id == user_id,
            topic.origin == models.TopicOrigin.MANUAL,
            topic.is_group.is_(False),
            topic.marker_keywords.is_not(None),
        )
        .all()
    )
    text = topic_text.build_email_search_text(email)
    return [
        row
        for row in topics
        if any(keyword.lower() in text for keyword in topic_text.load_marker_keywords(row.marker_keywords))
    ]


def _contains_word(text: str, keyword: str) -> bool:
    """Whether ``keyword`` stands in ``text`` on its own, not inside a longer word (both lowercase)."""
    # An edge that is no letter or digit ends the word itself: "CCS-" matches "CCS-1234".
    before = r"(?<!\w)" if re.match(r"\w", keyword) else ""
    after = r"(?!\w)" if re.search(r"\w$", keyword) else ""
    return re.search(before + re.escape(keyword) + after, text) is not None


def _rank(group: models.TrackedTopic, headline: str, text: str) -> tuple[bool, int, int, int] | None:
    """How well a group fits a mail (higher is better), or ``None`` when no keyword matches."""
    keywords = [keyword.lower() for keyword in topic_text.load_marker_keywords(group.marker_keywords)]
    hits = [keyword for keyword in keywords if _contains_word(text, keyword)]
    if not hits:
        return None
    in_headline = any(_contains_word(headline, keyword) for keyword in hits)
    return in_headline, len(hits), max(len(keyword) for keyword in hits), -group.id


class GroupMatcher:
    """The user's open groups with marker keywords, loaded once to match any number of mails."""

    def __init__(self, db: Session, user_id: int):
        """Loads the groups and what each sits under."""
        topic = models.TrackedTopic
        self._groups = (
            db.query(topic)
            .filter(
                topic.user_id == user_id,
                topic.is_group.is_(True),
                topic.marker_keywords.is_not(None),
                topic.status.not_in(CLOSED),
            )
            .all()
        )
        self._above = {group.id: wiki_hierarchy.topic_ancestor_ids(db, group) for group in self._groups}

    def best(self, sender: str | None, subject: str | None, *texts: str | None) -> models.TrackedTopic | None:
        """The one group whose keywords fit a mail best, or ``None``."""
        headline = f"{sender or ''}\n{subject or ''}".lower()
        text = "\n".join([headline, *(value.lower() for value in texts if value)])
        ranks = {group: rank for group in self._groups if (rank := _rank(group, headline, text)) is not None}
        above = {ancestor for group in ranks for ancestor in self._above[group.id]}
        return max((group for group in ranks if group.id not in above), key=lambda group: ranks[group], default=None)


def match_group(db: Session, user_id: int, email: models.EmailRecord) -> models.TrackedTopic | None:
    """The one group topic whose marker keywords fit the mail best, or ``None``."""
    return GroupMatcher(db, user_id).best(email.sender, email.subject, email.snippet, email.body)


def is_settled(
    topic: models.TrackedTopic | None, group: models.TrackedTopic | None, email: models.EmailRecord, title: str
) -> bool:
    """Whether a topic found in a mail needs nothing more: the user ignores it, or the mail's ``group`` covers it.

    ``topic`` is the existing topic of that name, if any. A group covers other groups, since a mail goes to one
    only, and a new topic about a single ticket: the mail's subject or the ``title`` names a ticket key.
    """
    if topic is not None:
        return topic.status == models.TopicStatus.IGNORED or (group is not None and topic.is_group)
    return group is not None and any(_TICKET_KEY.search(value) for value in (email.subject or "", title))
