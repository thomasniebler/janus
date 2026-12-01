"""Tests for the topic and wiki page trees: moves, group topics, backlinks, and links in synthesis."""

import pytest
from langchain_core.messages import AIMessage

from janus import models, security
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_toolboxes.wiki import build_wiki_tools
from janus.services import wiki_hierarchy, wiki_service, wiki_synthesis
from janus.services.knowledge_graph import normalize_name
from janus.services.topic_service import TopicService


class _FakeLlm:
    def __init__(self):
        self.prompts: list[str] = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return AIMessage(
            content="Summary [1].", usage_metadata={"input_tokens": 5, "output_tokens": 5, "total_tokens": 10}
        )


@pytest.fixture
def fake_llm(monkeypatch):
    """Installs a fake utility model for synthesis."""
    llm = _FakeLlm()

    class _Service:
        def __init__(self):
            self.llm = llm

    monkeypatch.setattr(wiki_synthesis.llm_service, "build_llm_service", lambda *args, **kwargs: _Service())
    return llm


def _user(db, username="alice"):
    user = models.User(username=username, hashed_password=security.security_service.get_password_hash("secret"))
    db.add(user)
    db.commit()
    return user


def _topic(db, user, title, **fields):
    topic = models.TrackedTopic(user_id=user.id, slug=normalize_name(title), title=title, **fields)
    db.add(topic)
    db.flush()
    return topic


def _page(db, user, title, body="", subject_type="entity", subject_id=None):
    page = models.WikiPage(
        user_id=user.id,
        slug=normalize_name(title).replace(" ", "-"),
        title=title,
        subject_type=subject_type,
        subject_id=subject_id,
        body=body,
        citations=[],
    )
    db.add(page)
    db.flush()
    return page


def _topic_page(db, user, title, **fields):
    topic = _topic(db, user, title, **fields)
    return topic, wiki_service.create_page(db, user.id, wiki_service.TOPIC, topic.id)


# --- Moving pages and topics -----------------------------------------------------


def test_moving_a_page_builds_the_tree_and_rejects_cycles(db):
    """Pages nest under each other; a page can never end up under itself or its own subpages."""
    user = _user(db)
    root, middle, leaf = (_page(db, user, title) for title in ("ETO Explorer", "ETO API", "ETO API auth"))
    wiki_hierarchy.move_page(db, user.id, middle.id, root.id)
    wiki_hierarchy.move_page(db, user.id, leaf.id, middle.id)

    assert [page.title for page in wiki_hierarchy.ancestors(db, leaf)] == ["ETO Explorer", "ETO API"]
    assert [page.title for page in wiki_hierarchy.children(db, root)] == ["ETO API"]
    for parent in (leaf.id, root.id):
        with pytest.raises(wiki_hierarchy.HierarchyError, match="under itself"):
            wiki_hierarchy.move_page(db, user.id, root.id, parent)

    wiki_hierarchy.move_page(db, user.id, middle.id, None)
    assert middle.parent_id is None and leaf.parent_id == middle.id


def test_cycles_are_caught_in_deep_trees(db):
    """Regression: the ancestor walk stopped after 32 levels, so a root could be moved under a deeper leaf."""
    user = _user(db)
    pages = [_page(db, user, f"Level {depth}") for depth in range(40)]
    for parent, child in zip(pages, pages[1:], strict=False):
        child.parent_id = parent.id
    db.flush()
    with pytest.raises(wiki_hierarchy.HierarchyError, match="under itself"):
        wiki_hierarchy.move_page(db, user.id, pages[0].id, pages[-1].id)
    assert len(wiki_hierarchy.ancestors(db, pages[-1])) == 39


def test_a_parent_must_belong_to_the_same_user(db):
    """Another user's page is not a parent, and does not leak by id."""
    alice, carol = _user(db), _user(db, "carol")
    mine, theirs = _page(db, alice, "Mine"), _page(db, carol, "Theirs")
    with pytest.raises(wiki_hierarchy.HierarchyError, match="not found"):
        wiki_hierarchy.move_page(db, alice.id, mine.id, theirs.id)
    with pytest.raises(wiki_service.WikiError, match="not found"):
        wiki_hierarchy.move_page(db, alice.id, theirs.id, None)


def test_topic_pages_follow_their_topics_both_ways(db):
    """Moving a topic page under a topic page moves the topic; moving a topic moves its page."""
    user = _user(db)
    eto, eto_page = _topic_page(db, user, "ETO Explorer")
    api, api_page = _topic_page(db, user, "ETO API")
    entity_page = _page(db, user, "Northwind")

    wiki_hierarchy.move_page(db, user.id, api_page.id, eto_page.id)
    assert api.parent_id == eto.id

    wiki_hierarchy.move_page(db, user.id, api_page.id, entity_page.id)
    assert api.parent_id is None and api_page.parent_id == entity_page.id

    wiki_hierarchy.set_topic_parent(db, user.id, api, eto.id)
    assert api_page.parent_id == eto_page.id
    with pytest.raises(wiki_hierarchy.HierarchyError):
        wiki_hierarchy.set_topic_parent(db, user.id, eto, api.id)


def test_topic_pages_created_later_are_filed_under_their_parent_topic(db):
    """A topic filed under another before either had a page lands in the tree once the pages exist."""
    user = _user(db)
    eto = _topic(db, user, "ETO Explorer")
    api = _topic(db, user, "ETO API", parent_id=eto.id)
    wiki_service.ensure_pages(db, user.id)
    assert wiki_hierarchy.sync_topic_pages(db, user.id) == 1
    api_page = wiki_service.page_for(db, user.id, wiki_service.TOPIC, api.id)
    assert api_page.parent_id == wiki_service.page_for(db, user.id, wiki_service.TOPIC, eto.id).id
    assert wiki_hierarchy.sync_topic_pages(db, user.id) == 0


def test_deleting_a_parent_lifts_its_children_a_level(db):
    """Subpages and subtopics of a deleted page or topic move up to its parent instead of dangling."""
    user = _user(db)
    top, middle, leaf = (_page(db, user, title) for title in ("Top", "Middle", "Leaf"))
    middle.parent_id, leaf.parent_id = top.id, middle.id
    db.flush()
    wiki_service._delete_page(db, middle)
    db.flush()
    db.refresh(leaf)
    assert leaf.parent_id == top.id

    grand = _topic(db, user, "Grand")
    parent = _topic(db, user, "Parent", parent_id=grand.id)
    child = _topic(db, user, "Child", parent_id=parent.id)
    db.commit()
    assert TopicService(db).delete_topic(user_id=user.id, topic_id=parent.id)
    db.refresh(child)
    assert child.parent_id == grand.id


# --- Group topics ----------------------------------------------------------------


def test_a_group_gathers_pages_under_a_new_group_topic(db):
    """The ETO Explorer case: sibling pages get a common parent that never matches mail on its own."""
    user = _user(db)
    _, api_page = _topic_page(db, user, "ETO Explorer API")
    ui_page = _page(db, user, "ETO Explorer UI")

    group = wiki_hierarchy.create_group(db, user.id, "ETO Explorer", [api_page.id, ui_page.id])

    topic = db.get(models.TrackedTopic, group.subject_id)
    assert topic.is_group and topic.marker_keywords is None and topic.status == models.TopicStatus.ACTIVE
    assert {page.title for page in wiki_hierarchy.children(db, group)} == {"ETO Explorer API", "ETO Explorer UI"}
    assert db.get(models.TrackedTopic, api_page.subject_id).parent_id == topic.id
    with pytest.raises(wiki_hierarchy.HierarchyError, match="already exists"):
        wiki_hierarchy.create_group(db, user.id, "ETO explorer", [])
    with pytest.raises(wiki_hierarchy.HierarchyError, match="title"):
        wiki_hierarchy.create_group(db, user.id, " ?! ", [])


def test_group_topics_need_no_description_or_keywords(db):
    """Editing a group topic does not demand what a manual mail-matching topic needs."""
    user = _user(db)
    group = wiki_hierarchy.create_group(db, user.id, "Research", [])
    db.commit()
    service = TopicService(db)
    topic = service.update_topic(user_id=user.id, topic_id=group.subject_id, summary="", marker_keywords=[])
    assert topic.summary is None and topic.is_group
    assert service.serialize_topic_summary(topic)["is_group"] is True


def test_group_topics_stay_out_of_the_dashboard_and_chat_context(db):
    """A group holds no news of its own, so the Topic Focus widget and the briefing context skip it."""
    db.add(models.Settings(topic_tracking_available=True, topic_tracking_max_context_topics=10))
    user = _user(db)
    _topic(db, user, "Acme renewal", status=models.TopicStatus.ACTIVE)
    wiki_hierarchy.create_group(db, user.id, "ETO Explorer", [])
    db.commit()
    service = TopicService(db)
    assert [topic["title"] for topic in service.build_active_topic_summary(user.id)] == ["Acme renewal"]
    assert {topic["title"] for topic in service.list_topics(user.id)} == {"Acme renewal", "ETO Explorer"}
    assert [topic["title"] for topic in service.build_context_topic_summary(user.id)] == ["Acme renewal"]


def test_topic_update_sets_and_clears_the_parent(db):
    """``parent_id`` on a topic update files it under another topic, rejects cycles, and clears with None."""
    user = _user(db)
    eto, api = _topic(db, user, "ETO"), _topic(db, user, "ETO API")
    db.commit()
    service = TopicService(db)
    assert service.update_topic(user_id=user.id, topic_id=api.id, parent_id=eto.id).parent_id == eto.id
    with pytest.raises(ValueError, match="under itself"):
        service.update_topic(user_id=user.id, topic_id=eto.id, parent_id=api.id)
    db.rollback()
    assert service.update_topic(user_id=user.id, topic_id=api.id, parent_id=None).parent_id is None


# --- Links -----------------------------------------------------------------------


def test_backlinks_find_pages_linking_by_title_or_slug(db):
    """``[[Title]]``, ``[[Title|label]]`` and ``[[slug]]`` count; other text and the page itself do not."""
    user = _user(db)
    target = _page(db, user, "ETO Explorer", body="Self link [[ETO Explorer]].")
    _page(db, user, "API", body="Part of [[eto explorer|the explorer]].")
    _page(db, user, "UI", body="See [[eto-explorer]].")
    _page(db, user, "Other", body="Mentions ETO Explorer without a link, and [[Something else]].")
    assert [page.title for page in wiki_hierarchy.backlinks(db, target)] == ["API", "UI"]


def test_related_titles_offer_parent_subpages_and_mentioned_pages(db):
    """Synthesis may link the parent, the subpages, and pages named in the passages; short titles never match."""
    user = _user(db)
    parent, page = _page(db, user, "ETO Explorer"), _page(db, user, "ETO API")
    page.parent_id = parent.id
    child = _page(db, user, "ETO API auth")
    child.parent_id = page.id
    for title in ("Northwind", "Bob", "Unrelated"):
        _page(db, user, title)
    db.flush()
    related = wiki_hierarchy.related_titles(db, page, "Northwind and Bob called about it.")
    assert related == ["ETO Explorer", "ETO API auth", "Northwind"]


def test_synthesis_offers_link_targets_and_lists_subpages(db, fake_llm):
    """The prompt names the pages it may link, and a parent page is written knowing its subpages."""
    user = _user(db)
    source = models.KnowledgeSource(user_id=user.id, source_type="email", owner_id=7, title="Mail", status="ready")
    db.add(source)
    db.flush()
    text = "ETO API ships with Northwind."
    db.add(
        models.KnowledgeChunk(
            source_id=source.id,
            user_id=user.id,
            ordinal=0,
            text=text,
            content_hash="h",
            char_count=29,
            token_estimate=7,
        )
    )
    eto, _ = _topic_page(db, user, "ETO Explorer", status=models.TopicStatus.ACTIVE)
    api = _topic(db, user, "ETO API", status=models.TopicStatus.ACTIVE, parent_id=eto.id)
    db.add(
        models.TopicEvidence(
            topic_id=api.id,
            source_type=models.TopicEvidenceSource.EMAIL,
            source_id=7,
            evidence_role=models.TopicEvidenceRole.TRIGGER,
        )
    )
    _page(db, user, "Northwind")
    db.commit()

    wiki_synthesis.run_synthesis(db, user.id, None)

    api_page = wiki_service.page_for(db, user.id, wiki_service.TOPIC, api.id)
    assert api_page.parent_id == wiki_service.page_for(db, user.id, wiki_service.TOPIC, eto.id).id
    api_prompt = next(prompt for prompt in fake_llm.prompts if "Topic: ETO API" in prompt)
    assert "<pages>\nETO Explorer\nNorthwind\n</pages>" in api_prompt
    inputs = wiki_synthesis.page_inputs(db, wiki_service.page_for(db, user.id, wiki_service.TOPIC, eto.id))
    assert "Subpages: ETO API" in inputs.subject


def test_read_wiki_tool_shows_the_tree(db):
    """The agent sees where a page sits: its parents and subpages."""
    user = _user(db)
    root, page, child = (_page(db, user, title) for title in ("ETO Explorer", "ETO API", "ETO API auth"))
    page.parent_id, child.parent_id = root.id, page.id
    db.commit()
    read_wiki = {tool.name: tool for tool in build_wiki_tools(ToolContext(db=db, user=user))}["read_wiki"]
    result = read_wiki.invoke({"page": "ETO API"})
    assert result["parents"] == ["ETO Explorer"] and result["subpages"] == ["ETO API auth"]


# --- API -------------------------------------------------------------------------


@pytest.fixture
def auth_client(client, db):
    """An authenticated client for user ``bob``."""
    _user(db, "bob")
    response = client.post("/api/auth/login", json={"username": "bob", "password": "secret"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


def test_hierarchy_api(auth_client, db):
    """Group, move, and read the tree through the API; cycles are 422, other users' pages 404."""
    bob = db.query(models.User).filter_by(username="bob").one()
    api_page = _page(db, bob, "ETO API", body="Links [[ETO UI]].")
    ui_page = _page(db, bob, "ETO UI")
    foreign = _page(db, _user(db, "carol"), "Carol's page")
    db.commit()

    created = auth_client.post("/api/wiki/groups", json={"title": "ETO Explorer", "child_ids": [api_page.id]})
    assert created.status_code == 201
    group = created.json()
    assert group["subject_type"] == "topic" and [child["title"] for child in group["children"]] == ["ETO API"]

    moved = auth_client.put(f"/api/wiki/pages/{ui_page.id}/parent", json={"parent_id": group["id"]})
    assert moved.status_code == 200
    detail = moved.json()
    assert detail["parent_id"] == group["id"] and [row["title"] for row in detail["ancestors"]] == ["ETO Explorer"]
    assert [row["title"] for row in detail["backlinks"]] == ["ETO API"]

    cycle = auth_client.put(f"/api/wiki/pages/{group['id']}/parent", json={"parent_id": ui_page.id})
    assert cycle.status_code == 422
    assert auth_client.put(f"/api/wiki/pages/{foreign.id}/parent", json={"parent_id": None}).status_code == 404
    assert auth_client.put(f"/api/wiki/pages/{ui_page.id}/parent", json={"parent_id": foreign.id}).status_code == 404
    listed = {page["title"]: page["parent_id"] for page in auth_client.get("/api/wiki/pages").json()}
    assert listed == {"ETO Explorer": None, "ETO API": group["id"], "ETO UI": group["id"]}

    topics = {topic["title"]: topic for topic in auth_client.get("/api/topics/").json()}
    assert topics["ETO Explorer"]["is_group"] is True


def test_topic_api_sets_the_parent(auth_client, db):
    """PATCH /api/topics/{id} with parent_id files the topic; a cycle is 422."""
    bob = db.query(models.User).filter_by(username="bob").one()
    eto, api = _topic(db, bob, "ETO", status=models.TopicStatus.ACTIVE), _topic(db, bob, "ETO API")
    db.commit()
    response = auth_client.patch(f"/api/topics/{api.id}", json={"parent_id": eto.id})
    assert response.status_code == 200 and response.json()["parent_id"] == eto.id
    assert auth_client.patch(f"/api/topics/{eto.id}", json={"parent_id": api.id}).status_code == 422


def test_topic_moves_guard_against_trees_that_disagree(db):
    """A page tree that differs from the topic tree never ends in a page cycle; a bad parent id is refused."""
    user = _user(db)
    eto, eto_page = _topic_page(db, user, "ETO Explorer")
    api, api_page = _topic_page(db, user, "ETO API")
    # By hand: the ETO page sits under the API page, while the topics have no parents yet.
    wiki_hierarchy.move_page(db, user.id, eto_page.id, api_page.id)
    assert eto.parent_id == api.id
    eto.parent_id = None  # the topic tree now disagrees with the page tree
    db.flush()
    with pytest.raises(wiki_hierarchy.HierarchyError, match="under itself"):
        wiki_hierarchy.set_topic_parent(db, user.id, api, eto.id)
    assert api.parent_id is None and api_page.parent_id is None
    with pytest.raises(wiki_hierarchy.HierarchyError, match="not found"):
        wiki_hierarchy.set_topic_parent(db, user.id, api, "1")
    wiki_hierarchy.set_topic_parent(db, user.id, api, "unset", unset="unset")
    assert api.parent_id is None

    # The sync never files a page under its own subpage either.
    api.parent_id = eto.id
    db.flush()
    assert wiki_hierarchy.sync_topic_pages(db, user.id) == 0
    assert api_page.parent_id is None


def test_entity_pages_are_written_knowing_their_subpages(db):
    """An entity page holding subpages lists them in its inputs, so it is rewritten when they change."""
    user = _user(db)
    entity = models.KnowledgeEntity(
        user_id=user.id, entity_type="project", name="ETO Explorer", normalized_name="eto explorer", aliases=[]
    )
    db.add(entity)
    db.flush()
    parent = wiki_service.create_page(db, user.id, wiki_service.ENTITY, entity.id)
    child = _page(db, user, "ETO UI")
    before = wiki_synthesis.page_inputs(db, parent)
    wiki_hierarchy.move_page(db, user.id, child.id, parent.id)
    after = wiki_synthesis.page_inputs(db, parent)
    assert "Subpages: ETO UI" in after.subject and "Subpages" not in before.subject
    assert after.input_hash != before.input_hash


def test_a_group_page_is_written_from_the_passages_its_subpages_cite(db, fake_llm):
    """A group with no sources of its own gets its subpages' passages, and goes stale when they change."""
    user = _user(db)
    source = models.KnowledgeSource(user_id=user.id, source_type="email", owner_id=8, title="Mail", status="ready")
    db.add(source)
    db.flush()
    chunk = models.KnowledgeChunk(
        source_id=source.id,
        user_id=user.id,
        ordinal=0,
        text="The API launched.",
        content_hash="a",
        char_count=17,
        token_estimate=4,
    )
    db.add(chunk)
    db.flush()
    child = _page(db, user, "ETO API")
    child.citations = [{"n": 1, "chunk_id": chunk.id, "source_id": source.id}, {"n": 2, "fact_id": 3}]
    group = wiki_hierarchy.create_group(db, user.id, "Zzyzx Explorer", [child.id])
    db.commit()

    inputs = wiki_synthesis.page_inputs(db, group)
    assert [row.id for row in inputs.chunks] == [chunk.id] and inputs.has_sources
    chunk.content_hash = "b"
    db.flush()
    assert wiki_synthesis.page_inputs(db, group).input_hash != inputs.input_hash

    wiki_synthesis.run_synthesis(db, user.id, None)
    assert any("Topic: Zzyzx Explorer" in prompt and "The API launched." in prompt for prompt in fake_llm.prompts)
    assert db.get(models.WikiPage, group.id).body
