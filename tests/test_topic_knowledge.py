"""Tests for the links between topics and lasting knowledge, and the overview both lists are built from."""

from datetime import timedelta

import pytest

from janus import models, security, time_utils
from janus.services import knowledge_graph, topic_knowledge, topic_links, wiki_hierarchy, wiki_service, wiki_synthesis
from janus.services.topic_service import TopicService


@pytest.fixture
def user(db):
    """The user everything here belongs to."""
    return _user(db, "alice")


def _user(db, username):
    user = models.User(username=username, hashed_password=security.security_service.get_password_hash("secret"))
    db.add(user)
    db.commit()
    return user


def _topic(db, user, title, **fields):
    topic = models.TrackedTopic(user_id=user.id, slug=knowledge_graph.normalize_name(title), title=title, **fields)
    db.add(topic)
    db.commit()
    return topic


def _entity(db, user, name, entity_type="person"):
    entity = models.KnowledgeEntity(
        user_id=user.id, name=name, normalized_name=knowledge_graph.normalize_name(name), entity_type=entity_type
    )
    db.add(entity)
    db.commit()
    return entity


def _headers(user):
    return {"Authorization": f"Bearer {security.security_service.create_access_token({'sub': user.username})}"}


def _by_title(rows):
    return {row["title"]: row for row in rows}


def test_a_concept_belongs_to_several_topics_and_outlives_them(client, db, user):
    """Created on one topic, linked to a second, and still there when one is finished and the other deleted."""
    move, budget = _topic(db, user, "Office move"), _topic(db, user, "Budget")
    created = client.post(
        "/api/topics/knowledge", json={"name": " Kanban ", "topic_id": move.id}, headers=_headers(user)
    )
    assert created.status_code == 201
    concept = created.json()
    assert (concept["title"], concept["type"]) == ("Kanban", "concept")
    for _ in range(2):  # linking twice is one link
        linked = client.put(f"/api/topics/{budget.id}/knowledge/{concept['id']}", headers=_headers(user))
        assert linked.status_code == 204

    found = client.get("/api/topics/overview", headers=_headers(user)).json()
    topics = _by_title(found["topics"])
    assert topics["Office move"]["knowledge_ids"] == topics["Budget"]["knowledge_ids"] == [concept["id"]]
    assert _by_title(found["knowledge"])["Kanban"]["topic_ids"] == [move.id, budget.id]

    TopicService(db).update_topic(user_id=user.id, topic_id=move.id, status=models.TopicStatus.RESOLVED)
    assert client.delete(f"/api/topics/{budget.id}", headers=_headers(user)).status_code == 204
    kept = _by_title(client.get("/api/topics/overview", headers=_headers(user)).json()["knowledge"])["Kanban"]
    assert kept["topic_ids"] == [move.id]
    assert kept["page_id"] is not None


def test_unlinking_keeps_both_and_clears_the_filing(client, db, user):
    """Taking a person out of a topic leaves the person, also where the page was filed under the topic's page."""
    topic, person = _topic(db, user, "Office move"), _entity(db, user, "Mira Fields")
    topic_page = wiki_service.create_page(db, user.id, "topic", topic.id)
    page = wiki_service.create_page(db, user.id, "entity", person.id)
    wiki_hierarchy.move_page(db, user.id, page.id, topic_page.id)
    db.commit()
    assert topic_knowledge.overview(db, user.id)["topics"][0]["knowledge_ids"] == [person.id]

    assert client.delete(f"/api/topics/{topic.id}/knowledge/{person.id}", headers=_headers(user)).status_code == 204
    db.refresh(page)
    assert page.parent_id is None
    found = topic_knowledge.overview(db, user.id)
    assert found["topics"][0]["knowledge_ids"] == []
    assert found["knowledge"][0]["title"] == "Mira Fields"


def test_a_new_concept_takes_an_entry_that_exists_by_that_name(db, user):
    """Typing a person's name does not make a second entry."""
    person = _entity(db, user, "Mira Fields")
    assert topic_knowledge.create_concept(db, user.id, "mira  fields").id == person.id
    assert db.query(models.KnowledgeEntity).count() == 1


@pytest.mark.parametrize("name", ["", "  ", "x" * 201])
def test_a_concept_needs_a_usable_name(client, user, name):
    """Blank and overlong names are refused."""
    response = client.post("/api/topics/knowledge", json={"name": name}, headers=_headers(user))
    assert response.status_code == 422


def test_only_entries_without_sources_can_be_deleted(client, db, user):
    """A mistyped concept goes with its page and links; one that sources mention stays."""
    topic = _topic(db, user, "Office move")
    typo = topic_knowledge.create_concept(db, user.id, "Kanbna", topic.id)
    used = _entity(db, user, "Kanban", "concept")
    other = _entity(db, user, "Mira Fields")
    db.add(models.KnowledgeRelation(user_id=user.id, subject_id=other.id, object_id=used.id, predicate="uses"))
    db.commit()
    assert client.delete(f"/api/topics/knowledge/{typo.id}", headers=_headers(user)).status_code == 204
    assert client.delete(f"/api/topics/knowledge/{used.id}", headers=_headers(user)).status_code == 409
    assert db.query(models.TopicKnowledge).count() == 0
    assert db.query(models.WikiPage).count() == 0
    assert {row.name for row in db.query(models.KnowledgeEntity)} == {"Kanban", "Mira Fields"}


def test_other_users_entries_and_topics_are_not_found(client, db, user):
    """Nothing of somebody else can be linked, unlinked, deleted or seen."""
    other = _user(db, "bob")
    mine, theirs = _topic(db, user, "Mine"), _topic(db, other, "Theirs")
    own_entity, foreign = _entity(db, user, "Mira"), _entity(db, other, "Jonas")
    headers = _headers(user)
    for topic_id, entity_id in ((mine.id, foreign.id), (theirs.id, own_entity.id)):
        assert client.put(f"/api/topics/{topic_id}/knowledge/{entity_id}", headers=headers).status_code == 404
        assert client.delete(f"/api/topics/{topic_id}/knowledge/{entity_id}", headers=headers).status_code == 404
    assert client.delete(f"/api/topics/knowledge/{foreign.id}", headers=headers).status_code == 404
    made = client.post("/api/topics/knowledge", json={"name": "Kanban", "topic_id": theirs.id}, headers=headers)
    assert made.status_code == 404
    topic_knowledge.link(db, other.id, theirs.id, foreign.id)
    found = client.get("/api/topics/overview", headers=headers).json()
    assert [row["title"] for row in found["topics"]] == ["Mine"]
    assert found["knowledge"] == []


def test_pruning_keeps_what_the_user_linked(db, user):
    """An entity nothing mentions any more goes, unless the user linked or created it."""
    _entity(db, user, "Loose end")
    topic_knowledge.create_concept(db, user.id, "Kanban")
    ids = {row.id for row in db.query(models.KnowledgeEntity)}
    knowledge_graph._prune_entities(db, ids)
    db.commit()
    assert [row.name for row in db.query(models.KnowledgeEntity)] == ["Kanban"]


def test_a_page_without_subject_stays_reachable(db, user):
    """A page the user edited outlives its subject and is listed as a page."""
    page = models.WikiPage(
        user_id=user.id, slug="old", title="Old notes", subject_type="entity", subject_id=999, body="x", citations=[]
    )
    db.add(page)
    db.commit()
    [row] = topic_knowledge.overview(db, user.id)["knowledge"]
    assert (row["id"], row["type"], row["page_id"], row["written"]) == (None, "page", page.id, True)


def test_suggestions_come_from_the_topics_mail(client, db, user):
    """Entities the topic's mail mentions are offered until they are linked."""
    topic, person = _topic(db, user, "Office move"), _entity(db, user, "Mira Fields")
    account = models.EmailAccount(user_id=user.id, name="Work")
    db.add(account)
    db.flush()
    mail = models.EmailRecord(account_id=account.id, message_id="<a>", subject="Keys", sender="a@example.com")
    db.add(mail)
    db.flush()
    db.add(
        models.TopicEvidence(
            topic_id=topic.id,
            source_type=models.TopicEvidenceSource.EMAIL,
            source_id=mail.id,
            evidence_role=models.TopicEvidenceRole.TRIGGER,
        )
    )
    source = models.KnowledgeSource(user_id=user.id, source_type="email", owner_id=mail.id, title="Keys")
    db.add(source)
    db.flush()
    chunk = models.KnowledgeChunk(
        source_id=source.id,
        user_id=user.id,
        ordinal=0,
        text="Mira has the keys",
        content_hash="h",
        char_count=17,
        token_estimate=5,
    )
    db.add(chunk)
    db.flush()
    db.add(models.KnowledgeMention(entity_id=person.id, chunk_id=chunk.id, user_id=user.id))
    db.commit()

    def suggested():
        found = client.get(f"/api/topics/{topic.id}/contents", headers=_headers(user)).json()
        return [row["title"] for row in found["suggested_knowledge"]]

    assert suggested() == ["Mira Fields"]
    topic_knowledge.link(db, user.id, topic.id, person.id)
    assert suggested() == []


def test_a_topics_page_sums_up_linked_knowledge_but_never_its_own_ancestor(db, user):
    """Linked pages feed the topic's page like subpages do; a page above it does not."""
    topic = _topic(db, user, "Office move")
    topic_page = wiki_service.create_page(db, user.id, "topic", topic.id)
    below = topic_knowledge.create_concept(db, user.id, "Kanban", topic.id)
    above = topic_knowledge.create_concept(db, user.id, "Relocation", topic.id)
    above_page = wiki_service.page_for(db, user.id, "entity", above.id)
    topic_page.parent_id = above_page.id
    db.commit()
    assert [page.subject_id for page in wiki_hierarchy.gathered(db, topic_page)] == [below.id]
    assert "Kanban" in wiki_synthesis._subpages_line(db, topic_page)


def test_merging_entities_moves_their_topics(db, user):
    """Accepting a merge keeps the links of both, once each."""
    first, second = _topic(db, user, "Office move"), _topic(db, user, "Budget")
    keep = topic_knowledge.create_concept(db, user.id, "Kanban", first.id)
    gone = topic_knowledge.create_concept(db, user.id, "Kanban board", first.id)
    topic_knowledge.link(db, user.id, second.id, gone.id)
    suggestion = db.query(models.KnowledgeMergeSuggestion).one()  # made for the similar name
    assert {suggestion.entity_id, suggestion.duplicate_id} == {keep.id, gone.id}
    knowledge_graph.accept_suggestion(db, user.id, suggestion.id)
    links = {(row.topic_id, row.entity_id) for row in db.query(models.TopicKnowledge)}
    survivor = db.query(models.KnowledgeEntity).one()
    assert links == {(first.id, survivor.id), (second.id, survivor.id)}


def test_unknown_topic_has_no_suggestions(db, user):
    """Asking about a topic that is not there is an error, not an empty list."""
    with pytest.raises(topic_links.TopicLinkError):
        topic_knowledge.suggested(db, user.id, 999)


def test_deleting_a_topic_deletes_its_text_and_keeps_what_was_linked(client, db, user):
    """Also a text the user wrote goes, as the question before it says; the linked entry keeps its page."""
    move, kanban = _topic(db, user, "Office move"), _entity(db, user, "Kanban", "concept")
    page = wiki_service.create_page(db, user.id, wiki_service.TOPIC, move.id)
    wiki_service.publish(db, page, "My own words", author=wiki_service.AUTHOR_USER)
    db.commit()
    topic_knowledge.link(db, user.id, move.id, kanban.id)
    assert client.delete(f"/api/topics/{move.id}", headers=_headers(user)).status_code in (200, 204)
    found = client.get("/api/topics/overview", headers=_headers(user)).json()
    assert found["topics"] == [] and [row["title"] for row in found["knowledge"]] == ["Kanban"]
    assert db.query(models.WikiPageRevision).count() == 0


def test_a_topic_runs_again_when_its_snooze_is_over(client, db, user):
    """Opening the page is enough; nothing else has to look at the topic first."""
    past = time_utils.utcnow() - timedelta(hours=1)
    _topic(db, user, "Tax return", status=models.TopicStatus.SNOOZED, snoozed_until=past)
    _topic(db, user, "Garden", status=models.TopicStatus.SNOOZED, snoozed_until=past + timedelta(days=2))
    found = _by_title(client.get("/api/topics/overview", headers=_headers(user)).json()["topics"])
    assert (found["Tax return"]["status"], found["Garden"]["status"]) == ("active", "snoozed")
