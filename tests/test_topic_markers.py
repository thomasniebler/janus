"""Mail filed under topics and group topics by marker keywords, and what becomes a topic inside a group."""

import itertools
from datetime import datetime

import pytest
from thread_fixtures import user as user

from janus import llm_service, models
from janus.agent_toolboxes.mail_processing import build_mail_processing_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.services import topic_markers, wiki_hierarchy
from janus.services.topic_service import TopicService

_ids = itertools.count(1)


@pytest.fixture
def account(db, user):
    """The user's mailbox."""
    row = models.EmailAccount(name="Work", email="work@example.com", password="x", user_id=user.id)
    db.add_all([row, models.Settings()])
    db.commit()
    return row


@pytest.fixture
def found(monkeypatch):
    """The topics the model finds in each mail; tests fill the list."""
    topics: list[dict] = []

    class _Llm:
        def extract_email_topics(self, email_data, topic_context):
            return topics

    monkeypatch.setattr(llm_service, "small_job_service", lambda *args, **kwargs: _Llm())
    return topics


def _topic(db, user, title, keywords=None, **fields):
    fields = {"origin": models.TopicOrigin.MANUAL, "status": models.TopicStatus.ACTIVE, "user_confirmed": True} | fields
    row = models.TrackedTopic(
        user_id=user.id,
        title=title,
        slug=title.lower().replace(" ", "-"),
        marker_keywords=topic_markers.topic_text.dump_marker_keywords(keywords),
        **fields,
    )
    db.add(row)
    db.commit()
    return row


def _group(db, user, title, keywords=None, **fields):
    return _topic(db, user, title, keywords, is_group=True, **fields)


def _mail(db, account, subject, sender="news@example.com", text="Hello", priority=models.Priority.DIGEST):
    row = models.EmailRecord(
        account_id=account.id,
        message_id=f"<marker-{next(_ids)}>",
        subject=subject,
        sender=sender,
        snippet=text,
        body=text,
        priority=priority,
        received_at=datetime(2026, 12, 30, 9, 0),
    )
    db.add(row)
    db.commit()
    return row


def _candidate(title, **fields):
    return {"title": title, "summary": "About it.", "confidence": "high", "status_hint": "active"} | fields


def _capture(db, user, mail):
    topics = TopicService(db).capture_email_topics(mail, user_id=user.id, planner_context={})
    db.commit()
    return sorted(topic.title for topic in topics)


def _evidence(db, topic):
    return db.query(models.TopicEvidence).filter_by(topic_id=topic.id).count()


# --- Storing the keywords ----------------------------------------------------------


def test_a_groups_keywords_are_created_read_edited_and_removed(client, db, user):
    """A group takes keywords without a description, and can lose them again; other topics keep needing both."""
    created = client.post("/api/wiki/groups", json={"title": "AI", "marker_keywords": [" AI ", "ai", "LLM"]})
    assert created.status_code == 201
    topic = db.query(models.TrackedTopic).filter_by(title="AI").one()
    url = f"/api/topics/{topic.id}"
    assert client.get(url).json()["marker_keywords"] == ["AI", "LLM"]

    assert client.patch(url, json={"marker_keywords": ["GPT"]}).json()["marker_keywords"] == ["GPT"]
    cleared = client.patch(url, json={"marker_keywords": []})
    assert cleared.status_code == 200 and cleared.json()["marker_keywords"] == [] and cleared.json()["is_group"]

    plain = client.post("/api/wiki/groups", json={"title": "Research"})
    assert plain.status_code == 201
    ordinary = _topic(db, user, "Blog", ["blog"], summary="Posts.")
    assert client.patch(f"/api/topics/{ordinary.id}", json={"marker_keywords": []}).status_code == 422
    assert client.patch(f"/api/topics/{ordinary.id}", json={"summary": ""}).status_code == 422


def test_topics_name_their_group_and_a_group_lists_its_topics(client, db, user):
    """The list says what a topic is filed under; the group's page lists it, ignored ones aside."""
    group = _group(db, user, "AI", ["AI"])
    child = _topic(db, user, "Local models", ["ollama"], summary="x", parent_id=group.id)
    _topic(db, user, "Hype", ["hype"], summary="x", parent_id=group.id, status=models.TopicStatus.IGNORED)
    listed = {row["title"]: row["parent"] for row in client.get("/api/topics/").json()}
    assert listed["Local models"] == {"id": group.id, "title": "AI"} and listed["AI"] is None
    subtopics = client.get(f"/api/topics/{group.id}/contents").json()["subtopics"]
    assert subtopics == [{"id": child.id, "title": "Local models", "status": "active"}]


# --- Matching ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("keyword", "subject", "matches"),
    [
        ("AI", "The AI weekly", True),
        ("ai", "What's new in AI?", True),
        ("AI", "Your daily mail is available", False),
        ("CCS", "[JIRA] (CCS-1234) Login fails", True),
        ("CCS-", "[JIRA] (CCS-1234) Login fails", True),
        ("C++", "C++ news", True),
        ("software engineering", "Software Engineering Daily", True),
        ("(a+)+$", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa!", False),
    ],
)
def test_a_groups_keywords_match_whole_words(db, user, account, keyword, subject, matches):
    """A short keyword such as "AI" never matches inside another word, and a keyword is no pattern."""
    group = _group(db, user, "Group", [keyword])
    assert topic_markers.match_group(db, user.id, _mail(db, account, subject)) == (group if matches else None)


def test_other_topics_still_match_inside_words(db, user, account, found):
    """The keywords of an ordinary topic keep matching any part of the text."""
    _topic(db, user, "Blog", ["blog"], summary="Posts.")
    assert _capture(db, user, _mail(db, account, "Myblogpost is live")) == ["Blog"]


def test_a_mail_goes_to_the_best_of_several_groups(db, user, account):
    """Sender or subject beats the text, then more keywords, then the longer keyword, then the older group."""
    ai = _group(db, user, "AI", ["AI", "LLM"])
    software = _group(db, user, "Software", ["code", "engineering"])

    def best(subject, text="Hello"):
        return topic_markers.match_group(db, user.id, _mail(db, account, subject, text=text))

    assert best("Engineering weekly", "AI and LLM news") == software
    assert best("AI, LLM and engineering") == ai
    assert best("AI for engineering") == software
    _group(db, user, "Machines", ["AI"])
    assert best("AI") == ai


def test_the_narrower_of_nested_groups_wins(db, user, account, found):
    """A group above another matching one is left out, however many topics lie between them."""
    work = _group(db, user, "Work", ["Jira", "CCS"])
    between = _topic(db, user, "Platform", ["platform"], summary="x", parent_id=work.id)
    ccs = _group(db, user, "CCS", ["CCS"], parent_id=between.id)
    assert _capture(db, user, _mail(db, account, "Jira: CCS news")) == ["CCS"]
    assert (_evidence(db, ccs), _evidence(db, work)) == (1, 0)
    assert _capture(db, user, _mail(db, account, "Jira maintenance")) == ["Work"]


def test_a_loop_in_the_tree_does_not_hang_matching(db, user, account):
    """Corrupt data (two groups above each other) ends the walk; no group is then the narrower one."""
    first = _group(db, user, "One", ["AI"])
    second = _group(db, user, "Two", ["AI"], parent_id=first.id)
    first.parent_id = second.id
    db.commit()
    assert topic_markers.match_group(db, user.id, _mail(db, account, "AI")) is None


@pytest.mark.parametrize("status", [models.TopicStatus.RESOLVED, models.TopicStatus.IGNORED])
def test_closed_groups_and_other_users_groups_take_no_mail(db, user, account, status):
    """A group the user is done with is skipped, and so is somebody else's."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    _group(db, other, "Theirs", ["AI"])
    _group(db, user, "Closed", ["AI"], status=status)
    assert topic_markers.match_group(db, user.id, _mail(db, account, "AI")) is None


# --- Topics found in a mail ------------------------------------------------------------


def test_a_topic_found_in_a_groups_mail_becomes_its_subtopic(db, user, account, found):
    """It is filed under the group as a candidate, needs a second mail as ever, and its wiki page follows."""
    page = wiki_hierarchy.create_group(db, user.id, "CCS", [], marker_keywords=["CCS"])
    db.commit()
    group = db.get(models.TrackedTopic, page.subject_id)
    found.append(_candidate("Login rework"))
    assert _capture(db, user, _mail(db, account, "CCS: login rework starts")) == ["CCS", "Login rework"]
    child = db.query(models.TrackedTopic).filter_by(title="Login rework").one()
    assert (child.parent_id, child.status) == (group.id, models.TopicStatus.CANDIDATE)
    assert not child.user_confirmed

    second = _mail(db, account, "CCS: login rework, week two")
    _capture(db, user, second)
    _capture(db, user, second)  # the same mail again adds nothing
    db.refresh(child)
    assert child.status == models.TopicStatus.ACTIVE
    assert (_evidence(db, group), _evidence(db, child)) == (2, 2)
    assert db.query(models.TrackedTopic).count() == 2


@pytest.mark.parametrize(
    ("subject", "title"),
    [("[JIRA] (CCS-1234) Login fails", "Login fails"), ("Update from CCS", "CCS-1234 login")],
)
def test_a_single_ticket_gets_no_topic_inside_a_group(db, user, account, found, subject, title):
    """However many mails a ticket sends, they all go to the group."""
    group = _group(db, user, "CCS", ["CCS"])
    found.append(_candidate(title, dedupe_hint="login fails"))
    for _ in range(3):
        assert _capture(db, user, _mail(db, account, subject)) == ["CCS"]
    assert db.query(models.TrackedTopic).count() == 1
    assert _evidence(db, group) == 3


def test_topics_that_exist_are_not_moved(db, user, account, found):
    """A topic from before keeps its place and still gets the mail, also when it is about one ticket."""
    _group(db, user, "CCS", ["CCS"])
    old = _topic(db, user, "ccs-1234", origin=models.TopicOrigin.AUTO, user_confirmed=False)
    found.append(_candidate("CCS-1234"))
    assert _capture(db, user, _mail(db, account, "CCS-1234 closed")) == ["CCS", "CCS-1234"]
    db.refresh(old)
    assert old.parent_id is None and _evidence(db, old) == 1


def test_the_model_cannot_put_a_mail_into_a_second_group(db, user, account, found):
    """The keywords decide; the group itself named by the model counts once."""
    ai = _group(db, user, "AI", ["AI"])
    software = _group(db, user, "Software", ["code"])
    found.extend([_candidate("Software"), _candidate("AI")])
    assert _capture(db, user, _mail(db, account, "AI weekly")) == ["AI"]
    assert (_evidence(db, ai), _evidence(db, software)) == (1, 0)


def test_without_a_matching_group_nothing_changes(db, user, account, found):
    """Groups without keywords take nothing, and tickets elsewhere still become topics of their own."""
    group = _group(db, user, "Research")
    _group(db, user, "AI", ["AI"])
    found.append(_candidate("CCS-1234 login"))
    assert _capture(db, user, _mail(db, account, "CCS-1234 login")) == ["CCS-1234 login"]
    topic = db.query(models.TrackedTopic).filter_by(title="CCS-1234 login").one()
    assert topic.parent_id is None and _evidence(db, group) == 0


def test_mail_out_of_scope_is_not_filed(db, user, account, found):
    """Spam, and all mail while topic tracking is off, reaches no group."""
    _group(db, user, "AI", ["AI"])
    assert _capture(db, user, _mail(db, account, "AI", priority=models.Priority.SPAM)) == []
    TopicService(db).get_or_create_preference(user.id).enabled = False
    db.commit()
    assert _capture(db, user, _mail(db, account, "AI")) == []


# --- Mail processed by the Mail processing automation --------------------------------------


@pytest.fixture
def tools(db, user):
    """The tools the Mail processing run uses."""
    built = build_mail_processing_tools(ToolContext(db=db, user=user, connected_capabilities=frozenset()))
    return {tool.name: tool for tool in built}


def test_classifying_a_mail_files_it_by_keywords(db, user, account, tools):
    """The run does not have to think of it: setting the priority is enough, and spam stays out."""
    group = _group(db, user, "AI", ["AI"])
    _topic(db, user, "Blog", ["blog"], summary="Posts.")
    mail = _mail(db, account, "AI news for your blog")
    args = {"email_id": mail.id, "priority": "DIGEST", "reasoning": "A newsletter."}
    assert tools["set_email_priority"].invoke(args)["topics"] == ["Blog", "AI"]
    tools["set_email_priority"].invoke(args)
    assert _evidence(db, group) == 1
    spam = _mail(db, account, "AI AI AI")
    answer = tools["set_email_priority"].invoke({"email_id": spam.id, "priority": "SPAM", "reasoning": "Junk."})
    assert answer["topics"] == [] and _evidence(db, group) == 1


def test_a_topic_the_run_tracks_follows_the_same_rules(db, user, account, tools):
    """A new topic goes under the group; a single ticket stays with the group."""
    group = _group(db, user, "CCS", ["CCS"])
    mail = _mail(db, account, "CCS: login rework starts")
    answer = tools["track_email_topic"].invoke({"email_id": mail.id, "title": "Login rework"})
    assert [topic["title"] for topic in answer["topics"]] == ["Login rework", "CCS"]
    assert db.query(models.TrackedTopic).filter_by(title="Login rework").one().parent_id == group.id
    ticket = _mail(db, account, "(CCS-77) Broken link")
    answer = tools["track_email_topic"].invoke({"email_id": ticket.id, "title": "Broken link"})
    assert [topic["title"] for topic in answer["topics"]] == ["CCS"] and answer["recorded"]


@pytest.mark.parametrize("priority", [models.Priority.SPAM, models.Priority.DIGEST])
def test_a_tracked_mail_out_of_scope_does_not_reach_the_group(db, user, account, tools, priority):
    """Spam, and digest mail when only important mail counts, stays out of the group; its topic is still filed there."""
    group = _group(db, user, "CCS", ["CCS"])
    TopicService(db).get_or_create_preference(user.id).extraction_scope = models.TopicExtractionScope.IMPORTANT_ONLY
    db.commit()
    mail = _mail(db, account, "CCS: login rework starts", priority=priority)
    answer = tools["track_email_topic"].invoke({"email_id": mail.id, "title": "Login rework"})
    assert [topic["title"] for topic in answer["topics"]] == ["Login rework"]
    assert _evidence(db, group) == 0
    assert db.query(models.TrackedTopic).filter_by(title="Login rework").one().parent_id == group.id


def test_trouble_with_topics_keeps_the_classification(db, user, account, tools, monkeypatch):
    """A failing match is logged; the priority stays."""

    def fail(*args, **kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr(topic_markers, "match_group", fail)
    mail = _mail(db, account, "AI")
    answer = tools["set_email_priority"].invoke({"email_id": mail.id, "priority": "IMPORTANT", "reasoning": "x"})
    assert answer["topics"] == []
    db.refresh(mail)
    assert mail.priority == models.Priority.IMPORTANT


def test_the_digest_files_a_mail_under_its_group_first(db, user, account, found):
    """The digest uses a mail's first topic, so mails of one group stay together, a pinned subtopic or not."""
    group = _group(db, user, "CCS", ["CCS"])
    found.append(_candidate("Login rework"))
    mail = _mail(db, account, "CCS: login rework starts")
    _capture(db, user, mail)
    db.query(models.TrackedTopic).filter_by(title="Login rework").one().pinned = True
    db.commit()
    badges = TopicService(db).list_topic_badges_for_source_ids(
        user_id=user.id, source_type=models.TopicEvidenceSource.EMAIL, source_ids=[mail.id]
    )
    assert [badge["title"] for badge in badges[mail.id]] == [group.title, "Login rework"]
