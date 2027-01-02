"""Memory facts age: Janus asks about old facts it keeps using, and shows what a reply looked up (#241)."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from thread_fixtures import user as user

from janus import models
from janus.agent_toolboxes.memory import build_memory_tools
from janus.agent_toolboxes.shared import ToolContext, TurnSource, TurnTrace
from janus.services import memory_aging, memory_review, waiting_list
from janus.services.memory_service import MemoryService
from janus.time_utils import utcnow
from janus.websocket import chat_frames

NOW = utcnow().replace(tzinfo=None)
OLD = NOW - memory_aging.AFTER - timedelta(days=1)


def _fact(db, owner, summary: str, *, reads: int = 9, created=OLD, confirmed=None) -> models.AgentMemoryFact:
    row = models.AgentMemoryFact(
        user_id=owner.id,
        summary=summary,
        source=models.AgentMemorySource.AGENT,
        created_at=created,
        access_count=reads,
        user_confirmed_at=confirmed,
    )
    db.add(row)
    db.commit()
    return row


def test_old_often_used_facts_are_asked_about_the_most_used_first(db, user):
    """Up to three questions stand at a time; the rest waits for room."""
    rows = [_fact(db, user, f"Fact {reads}", reads=reads) for reads in (5, 30, 7, 12)]

    assert memory_aging.ask(db, user.id, NOW) == memory_aging.OPEN_AT_ONCE
    db.commit()

    assert {row.summary for row in memory_aging.asked(db, user.id)} == {"Fact 30", "Fact 12", "Fact 7"}
    assert rows[0].confirm_asked_at is None
    assert memory_aging.ask(db, user.id, NOW) == 0


@pytest.mark.parametrize("case", ["new", "rarely used", "confirmed lately", "archived", "foreign"])
def test_what_is_new_little_used_or_lately_confirmed_is_left_alone(db, user, case):
    """A fact has to be old for the user and in use to be worth a question."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    row = _fact(
        db,
        other if case == "foreign" else user,
        "Takes the train to work",
        reads=1 if case == "rarely used" else 9,
        created=NOW - timedelta(days=3) if case == "new" else OLD,
        confirmed=NOW - timedelta(days=10) if case == "confirmed lately" else None,
    )
    if case == "archived":
        row.status = models.AgentMemoryStatus.ARCHIVED
        db.commit()

    assert memory_aging.ask(db, user.id, NOW) == 0


def test_a_fact_the_user_confirmed_long_ago_is_asked_about_again(db, user):
    """Their own word ages too."""
    _fact(db, user, "Works at the harbour", confirmed=OLD)

    assert memory_aging.ask(db, user.id, NOW) == 1


def test_confirming_answers_the_question_and_dates_the_fact(client, db, user):
    """Sending the summary back unchanged is the user saying it is still right."""
    row = _fact(db, user, "Works at the harbour")
    memory_aging.ask(db, user.id, NOW)
    db.commit()
    listed = client.get("/api/memory/").json()[0]
    assert listed["confirm_asked_at"] and listed["user_confirmed_at"] is None

    answered = client.patch(f"/api/memory/{row.id}", json={"summary": row.summary}).json()

    assert answered["confirm_asked_at"] is None and answered["user_confirmed_at"]
    assert memory_aging.asked(db, user.id) == []
    db.refresh(row)
    assert memory_aging.ask(db, user.id, NOW) == 0  # not old any more


def test_a_fact_the_user_writes_is_confirmed_from_the_start(db, user):
    """The Memory page's own facts carry the day they were written."""
    row = MemoryService(db).create_fact(user_id=user.id, summary="Allergic to hazelnuts", user_stated=True)

    assert row.user_confirmed_at is not None


def test_the_question_waits_for_the_user_and_goes_with_the_fact(client, db, user):
    """Under "Waiting for you", after everything work stands still for; forgetting the fact answers it too."""
    row = _fact(db, user, "Works at the harbour", reads=12)
    memory_aging.ask(db, user.id, NOW)
    db.commit()

    (item,) = waiting_list.of(db, user).items
    assert (item.kind, item.id, item.is_blocking) == ("memory_check", row.id, False)
    assert item.title == "Is this still true? Works at the harbour"
    assert "I learned it on" in item.detail and "12 times" in item.detail
    assert item.open_url == "/memory"

    assert client.delete(f"/api/memory/{row.id}").status_code == 204
    assert waiting_list.of(db, user).items == []


def test_the_memory_review_asks_and_says_so(db, user, monkeypatch):
    """No model is needed for it: it also runs when the review has nothing else to do."""
    _fact(db, user, "Works at the harbour")
    for step in ("memory_learning.learn", "memory_screening.screen_facts", "memory_sorting.sort_facts"):
        module, name = step.split(".")
        empty = (0, 0, 0, 0) if name == "learn" else ((0, 0) if name == "screen_facts" else 0)
        monkeypatch.setattr(getattr(memory_review, module), name, lambda *_a, _empty=empty, **_k: _empty)
    monkeypatch.setattr(memory_review.skill_proposer, "propose", lambda *_a, **_k: 0)
    monkeypatch.setattr(memory_review, "_verify", lambda *_a, **_k: None)
    monkeypatch.setattr(memory_review, "_merge", lambda *_a, **_k: None)
    monkeypatch.setattr(memory_review, "_promote", lambda *_a, **_k: None)

    summary = memory_review.run_review(db, user.id, None)

    assert summary.asked == 1
    assert "Asked whether 1 old facts are still true." in summary.text()
    assert len(memory_aging.asked(db, user.id)) == 1


def test_a_turn_notes_each_fact_its_memory_tools_returned_once(db, user):
    """What the reply looked up, for the turn details."""
    chat = models.Conversation(user_id=user.id, title="Work")
    db.add(chat)
    db.commit()
    first = _fact(db, user, "Works at the harbour")
    first.source_conversation_id = chat.id
    _fact(db, user, "Takes the train to work")
    db.commit()
    trace = TurnTrace()
    tools = {tool.name: tool for tool in build_memory_tools(ToolContext(db=db, user=user, turn_trace=trace))}

    tools["list_memory_facts"].invoke({})
    tools["list_memory_facts"].invoke({})

    assert sorted(trace.sources.values(), key=lambda source: source.id) == [
        TurnSource("fact", first.id, "Works at the harbour", chat.id),
        TurnSource("fact", first.id + 1, "Takes the train to work", None),
    ]


def test_the_sources_frame_only_reaches_clients_that_show_tool_events():
    """An older client would print a frame it does not know."""
    event = chat_frames.turn_sources([{"kind": "fact", "id": 1, "text": "Works at the harbour", "conversation_id": 4}])

    assert event.frame.startswith("__TURN_SOURCES__:")
    assert chat_frames.parse(event.frame).kind == chat_frames.Kind.TURN_SOURCES
    assert chat_frames.Kind.TURN_SOURCES in chat_frames.TOOL_EVENT_KINDS
    assert SimpleNamespace(**chat_frames.parse(event.frame).data[0]).text == "Works at the harbour"


def test_still_true_under_waiting_confirms_a_long_fact_without_shortening_it(client, db, user):
    """The waiting list shows a shortened title; confirming there leaves the fact's own text whole."""
    long_summary = "Works at the harbour authority in the department that plans the dredging of the northern basin " * 2
    row = _fact(db, user, long_summary.strip())
    memory_aging.ask(db, user.id, NOW)
    db.commit()

    answered = client.patch(f"/api/memory/{row.id}", json={"confirmed": True}).json()

    assert answered["summary"] == long_summary.strip()
    assert answered["confirm_asked_at"] is None and answered["user_confirmed_at"]
    assert memory_aging.asked(db, user.id) == []
    assert client.patch(f"/api/memory/{row.id + 999}", json={"confirmed": True}).status_code == 404
