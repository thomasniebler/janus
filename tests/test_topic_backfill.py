"""Sorting stored mail and existing topics into a group: the preview, the picked topics, and doing it again."""

from datetime import datetime

import pytest
from thread_fixtures import user as user
from topic_fixtures import account as account
from topic_fixtures import make_group, make_mail, make_topic

from janus import models
from janus.mail import processor
from janus.services import wiki_hierarchy, wiki_service
from janus.services.topic_service import TopicService


def _url(group):
    return f"/api/topics/{group.id}/backfill"


def _preview(client, group):
    body = client.get(_url(group)).json()
    return body["mail_count"], [topic["title"] for topic in body["topics"]]


def _about(db, topic, *mails):
    for mail in mails:
        db.add(
            models.TopicEvidence(
                topic_id=topic.id,
                source_type=models.TopicEvidenceSource.EMAIL,
                source_id=mail.id,
                evidence_role=models.TopicEvidenceRole.TRIGGER,
            )
        )
    db.commit()


def _found(db, user, title, *mails, **fields):
    """A topic Janus found by itself in some mails."""
    fields = {"origin": models.TopicOrigin.AUTO, "user_confirmed": False} | fields
    topic = make_topic(db, user, title, **fields)
    _about(db, topic, *mails)
    return topic


def _evidence(db, topic):
    rows = db.query(models.TopicEvidence).filter_by(topic_id=topic.id).order_by(models.TopicEvidence.id)
    return [row.source_id for row in rows]


@pytest.fixture
def group(db, user):
    """A group for one Jira project."""
    return make_group(db, user, "CCS", ["CCS"])


def test_older_mail_and_topics_go_to_the_group_once(client, db, user, account, group):
    """The preview changes nothing; applying adds the mail and only the picked topics; a second time finds the rest."""
    newer = make_mail(db, account, "(CCS-2) Slow", received_at=datetime(2026, 12, 2))
    older = make_mail(db, account, "(CCS-1) Login", received_at=datetime(2026, 12, 1))
    make_mail(db, account, "Holiday photos")
    login = _found(db, user, "Login fails", older)
    slow = _found(db, user, "Slow page", newer, status=models.TopicStatus.CANDIDATE)
    seen = group.last_seen_at

    body = client.get(_url(group)).json()
    assert body["mail_count"] == 2
    assert {"id": login.id, "title": "Login fails", "status": "active", "mail_count": 1, "matching_mail_count": 1} in (
        body["topics"]
    )
    assert _evidence(db, group) == [] and login.parent_id is None

    done = client.post(_url(group), json={"topic_ids": [slow.id, 9999]})
    assert done.json() == {"mail_count": 2, "topic_count": 1}
    db.expire_all()
    assert _evidence(db, group) == [older.id, newer.id]
    assert (login.parent_id, slow.parent_id) == (None, group.id)
    # Filing is no confirmation: a watched topic still waits for its second mail.
    assert (slow.status, slow.user_confirmed) == (models.TopicStatus.CANDIDATE, False)
    assert group.last_seen_at == seen

    assert _preview(client, group) == (0, ["Login fails"])
    assert client.post(_url(group), json={"topic_ids": []}).json() == {"mail_count": 0, "topic_count": 0}


def test_topics_fit_by_title_or_by_most_of_their_mail(client, db, user, account, group):
    """A title decides; without a match there, more than half of a topic's mail must fit the group."""
    make_group(db, user, "AI", ["AI"])
    ccs = [make_mail(db, account, f"CCS part {n}") for n in range(2)]
    other = [make_mail(db, account, f"Garden {n}") for n in range(2)]
    _found(db, user, "Mostly", *ccs, other[0])
    _found(db, user, "Half", ccs[0], other[0])
    _found(db, user, "CCS-7 broken link")
    _found(db, user, "AI for tickets", *ccs)
    _found(db, user, "No mail")
    assert sorted(_preview(client, group)[1]) == ["CCS-7 broken link", "Mostly"]


def test_what_has_a_place_stays_there(client, db, user, account, group):
    """Topics under another topic or page, ignored ones, groups and the topics above are no candidates."""
    mail = make_mail(db, account, "CCS news")
    above = _found(db, user, "Work CCS", mail)
    group.parent_id = above.id
    _found(db, user, "Filed CCS", mail, parent_id=above.id)
    _found(db, user, "Ignored CCS", mail, status=models.TopicStatus.IGNORED)
    paged = _found(db, user, "Paged CCS", mail)
    person = models.WikiPage(
        user_id=user.id, slug="ada", title="Ada", subject_type="entity", subject_id=1, body="", citations=[]
    )
    db.add(person)
    db.flush()
    page = wiki_service.create_page(db, user.id, wiki_service.TOPIC, paged.id)
    wiki_hierarchy.move_page(db, user.id, page.id, person.id)
    db.commit()
    assert _preview(client, group) == (1, [])


def test_a_topic_above_the_group_only_in_the_wiki_is_left_out(client, db, user):
    """Topic page, entity page, group page: filing the topic under the group would close a loop of pages."""
    above = _found(db, user, "CCS overview")
    top = wiki_service.create_page(db, user.id, wiki_service.TOPIC, above.id)
    person = models.WikiPage(
        user_id=user.id, slug="ada", title="Ada", subject_type="entity", subject_id=1, body="", citations=[]
    )
    db.add(person)
    db.flush()
    wiki_hierarchy.move_page(db, user.id, person.id, top.id)
    page = wiki_hierarchy.create_group(db, user.id, "CCS", [], person.id, ["CCS"])
    db.commit()
    url = f"/api/topics/{page.subject_id}/backfill"
    assert client.get(url).json()["topics"] == []
    assert client.post(url, json={"topic_ids": [above.id]}).json() == {"mail_count": 0, "topic_count": 0}


def test_only_mail_that_counts_is_added(client, db, user, account, group):
    """Spam, mail not classified yet, other users' mail and mail of another group stay out."""
    make_mail(db, account, "CCS spam", priority=models.Priority.SPAM)
    make_mail(db, account, "CCS new", reasoning=processor.PENDING_TRIGGER_PROCESSING_REASON)
    narrower = make_group(db, user, "Login", ["login"], parent_id=group.id)
    make_mail(db, account, "CCS login")
    taken = make_mail(db, account, "CCS taken")
    _about(db, narrower, taken)
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.flush()
    theirs = models.EmailAccount(name="T", email="t@example.com", password="x", user_id=other.id)
    db.add(theirs)
    db.commit()
    make_mail(db, theirs, "CCS theirs")
    assert _preview(client, group) == (0, [])
    TopicService(db).get_or_create_preference(user.id).enabled = False
    make_mail(db, account, "CCS counts")
    assert _preview(client, group) == (0, [])


def test_only_an_open_group_with_keywords_looks_back(client, db, user):
    """Other topics, groups without keywords, closed groups and unknown ids are refused."""
    refused = [
        make_topic(db, user, "Blog", ["blog"], summary="x").id,
        make_group(db, user, "Plain").id,
        make_group(db, user, "Closed", ["x"], status=models.TopicStatus.RESOLVED).id,
        9999,
    ]
    for topic_id in refused:
        assert client.get(f"/api/topics/{topic_id}/backfill").status_code == 404
        assert client.post(f"/api/topics/{topic_id}/backfill", json={"topic_ids": []}).status_code == 404
