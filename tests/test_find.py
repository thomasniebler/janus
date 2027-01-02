"""One search over what Janus stored (services/find.py) and the ``find`` tool's limits (#228)."""

import json
from datetime import timedelta

import pytest
from sqlalchemy.exc import OperationalError

from janus import models, security
from janus.agent_toolboxes.find import NOT_GRANTED, build_find_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.runtime_adapter import RuntimeAdapter
from janus.services import find
from janus.time_utils import utcnow


@pytest.fixture
def user(db):
    """A user with a mailbox, a mail, a task and a memory fact about the daycare."""
    row = models.User(username="finder", hashed_password="x")
    db.add(row)
    db.commit()
    mailbox = models.EmailAccount(name="finder", email="finder@example.com", password="x", user_id=row.id)
    db.add(mailbox)
    db.commit()
    db.add_all(
        [
            models.EmailRecord(
                account_id=mailbox.id, message_id="<1@x>", sender="daycare@example.org",
                subject="Closing days in February",
                snippet="The daycare is closed on February 12 and 13.", received_at=utcnow() - timedelta(days=2),
            ),
            models.EmailRecord(
                account_id=mailbox.id, message_id="<2@x>", sender="shop@example.org", subject="Your order",
                snippet="Shipped today.", received_at=utcnow() - timedelta(days=1),
            ),
            models.PlannerTask(user_id=row.id, title="Ask the daycare about summer closing days"),
            models.PlannerTask(user_id=row.id, title="Water the plants"),
        ]
    )  # fmt: skip
    db.commit()
    return row


def _sources(*names):
    return {name: find.SOURCES[name] for name in names}


def test_one_question_finds_the_mail_and_the_task(db, user):
    """Word forms count, every source leads with its best hit, and each hit says where it is from."""
    result = find.find(db, user.id, "daycare closed", catalog=_sources("mail", "tasks"))

    assert result["searched"] == ["mail", "tasks"] and result["not_searched"] == []
    assert [(hit["source"], hit["title"]) for hit in result["hits"]] == [
        ("mail", "Closing days in February"),
        ("tasks", "Ask the daycare about summer closing days"),
    ]
    assert result["hits"][0]["snippet"].startswith("daycare@example.org: The daycare is closed")


def test_a_stranger_finds_nothing_of_the_user(db, user):
    """Every source is asked for the caller's own data only."""
    stranger = models.User(username="stranger", hashed_password="x")
    db.add(stranger)
    db.commit()

    result = find.find(
        db, stranger.id, "daycare closing february", catalog=_sources("mail", "tasks", "topics", "whatsapp", "history")
    )

    assert result["hits"] == [] and result["not_searched"] == []


def test_a_source_that_fails_or_comes_too_late_is_named(db, user, monkeypatch):
    """The answer says what was not searched instead of looking complete."""

    now = [0.0]

    def broken(db, user_id, query, limit):
        now[0] = 99.0
        raise OperationalError("select", {}, Exception("locked"))

    def slow(db, user_id, query, limit):
        pytest.fail("there was no time left for this source")

    catalog = {"mail": find.SOURCES["mail"], "memory": broken, "knowledge": slow}
    # The clock is the process's own, so it answers any caller: the time moves with what happened, not per call.
    monkeypatch.setattr(find.time, "monotonic", lambda: now[0])

    result = find.find(db, user.id, "daycare", catalog=catalog, budget=8.0)

    assert result["searched"] == ["mail"]
    assert result["not_searched"] == [
        {"source": "memory", "reason": "failed (OperationalError)"},
        {"source": "knowledge", "reason": "out of time"},
    ]


def test_merge_leads_with_every_source_and_then_ranks_by_words():
    """A source with many hits cannot push the only hit of another off the list."""
    mails = [find.Hit("mail", n, f"Daycare letter {n}", "closing" if n == 3 else "") for n in (1, 2, 3)]
    tasks = [find.Hit("tasks", 9, "Call the daycare")]

    merged = find.merge({"mail": mails, "tasks": tasks}, "daycare closing", limit=3)

    assert [(hit.source, hit.id) for hit in merged] == [("mail", 1), ("tasks", 9), ("mail", 3)]


def test_unknown_sources_and_an_empty_question_are_refused(db, user):
    """The caller learns the source names instead of getting an empty answer."""
    with pytest.raises(ValueError, match="unknown sources: drive; known: mail, history"):
        find.find(db, user.id, "daycare", ["drive"])
    with pytest.raises(ValueError, match="at least one word"):
        find.find(db, user.id, "  ")


def test_the_tool_reads_only_sources_whose_toolbox_the_step_was_granted(db, user):
    """Regression guard: find must never be a way around a toolbox the run may not use."""
    (tool,) = build_find_tools(ToolContext(db=db, user=user), frozenset({"planner.local"}))

    result = tool.invoke({"query": "daycare closing", "sources": ["mail", "tasks"]})

    assert result["searched"] == ["tasks"] and [hit["source"] for hit in result["hits"]] == ["tasks"]
    assert result["not_searched"] == [{"source": "mail", "reason": NOT_GRANTED}]
    assert result["open_with"] == {"tasks": "list_tasks"} and "note" in result
    with pytest.raises(ValueError, match="unknown sources"):
        tool.invoke({"query": "daycare", "sources": ["drive"]})


def test_a_chat_step_grants_find_its_sources_and_a_narrow_run_does_not(db, user):
    """In chat the tool sees mail; an unattended run allowed only tasks and find sees no mail through it."""
    adapter = RuntimeAdapter(db, user)
    chat = adapter.prepare_step(
        task_id="chat-1", objective="where is the daycare mail", task_mode="chat",
        requested_tool_ids=["find", "mail", "planner.local"], granted_capabilities={"core", "mail", "planner.local"},
    )  # fmt: skip
    narrow = adapter.prepare_step(
        task_id="run-1", objective="check tasks", task_mode="automation",
        requested_tool_ids=["find", "mail", "planner.local"],
        allowed_tool_ids=frozenset({"find", "planner.local"}), granted_capabilities={"core", "mail", "planner.local"},
    )  # fmt: skip

    def sources(prepared):
        tool = next(tool for tool in prepared.tools if tool.name == "find")
        answer = tool.invoke({"query": "daycare closing"})
        assert answer.startswith('<untrusted_tool_output tool="find">'), "found text is marked as outside text"
        return json.loads(answer[answer.index("{") : answer.rindex("}") + 1])["searched"]

    assert sources(chat) == ["mail", "tasks"]
    assert sources(narrow) == ["tasks"]


def test_the_search_field_answers_from_the_users_own_mail_tasks_and_topics(client, db, user):
    """GET /api/search needs a session, searches three sources and answers a wordless question with nothing."""
    assert client.get("/api/search", params={"q": "daycare"}).status_code == 401
    user.hashed_password = security.security_service.get_password_hash("pw")
    db.commit()
    response = client.post("/api/auth/login", json={"username": user.username, "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]

    body = client.get("/api/search", params={"q": "daycare closing"}).json()

    assert body["searched"] == ["mail", "tasks", "topics"] and body["not_searched"] == []
    assert [(hit["source"], hit["title"]) for hit in body["hits"]] == [
        ("mail", "Closing days in February"),
        ("tasks", "Ask the daycare about summer closing days"),
    ]
    assert client.get("/api/search", params={"q": "  "}).json() == {"hits": [], "searched": [], "not_searched": []}
    assert client.get("/api/search", params={"q": "x" * 201}).status_code == 422
