"""A mailbox, and builders for topics, groups and mails."""

import itertools
from datetime import datetime

import pytest

from janus import models
from janus.services import topic_text

_ids = itertools.count(1)


@pytest.fixture
def account(db, user):
    """The user's mailbox."""
    row = models.EmailAccount(name="Work", email="work@example.com", password="x", user_id=user.id)
    db.add_all([row, models.Settings()])
    db.commit()
    return row


def make_topic(db, user, title, keywords=None, **fields):
    """A confirmed topic of the user."""
    fields = {"origin": models.TopicOrigin.MANUAL, "status": models.TopicStatus.ACTIVE, "user_confirmed": True} | fields
    row = models.TrackedTopic(
        user_id=user.id,
        title=title,
        slug=title.lower().replace(" ", "-"),
        marker_keywords=topic_text.dump_marker_keywords(keywords),
        **fields,
    )
    db.add(row)
    db.commit()
    return row


def make_group(db, user, title, keywords=None, **fields):
    """A group topic."""
    return make_topic(db, user, title, keywords, is_group=True, **fields)


def make_mail(db, account, subject, sender="news@example.com", text="Hello", priority=models.Priority.DIGEST, **fields):
    """A stored mail."""
    row = models.EmailRecord(
        account_id=account.id,
        message_id=f"<marker-{next(_ids)}>",
        subject=subject,
        sender=sender,
        snippet=text,
        body=text,
        priority=priority,
        **{"received_at": datetime(2026, 12, 30, 9, 0)} | fields,
    )
    db.add(row)
    db.commit()
    return row
