"""Undo on the tool line: each of the four calls has an inverse, it works once, and only for ten minutes."""

import asyncio
import json
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from test_google_calendar_write import BERLIN, MAY_WRITE, _event, _owner, _stored
from test_google_calendar_write import google as google  # noqa: PLC0414  (fixture)
from thread_fixtures import user as user  # noqa: PLC0414  (fixture)

from janus import models, security
from janus.agent_toolboxes import calendar as calendar_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_tools import build_tool_set
from janus.services import tool_call_scope, tool_undo
from janus.services.agent_events import AGENT_PROMPT
from janus.services.agent_loop import AgentLoop
from janus.services.tool_undo_inverses import INVERSES
from janus.services.user_deletion import delete_user


def _call(db, owner, call_id: str, name: str, args: dict):
    """Run one tool as the chat does: under the id of its tool line."""
    tools = {tool.name: tool for tool in build_tool_set(db, owner)}
    with tool_call_scope.during_call(call_id):
        return tools[name].invoke(args)


def _mail(db, owner, **fields) -> models.EmailRecord:
    account = models.EmailAccount(name=f"box-{owner.id}", email="me@example.com", password="x", user_id=owner.id)
    db.add(account)
    db.flush()
    row = models.EmailRecord(
        account_id=account.id,
        message_id="m-1",
        subject="Your weekly numbers",
        sender="Stats <stats@example.com>",
        snippet="Numbers",
        priority=models.Priority.DIGEST,
        reasoning="Looks like a newsletter.",
        classification_confidence=models.ConfidenceLevel.HIGH,
        is_read=False,
        **fields,
    )
    db.add(row)
    db.commit()
    return row


def test_a_created_task_is_deleted_again_once(client, db, user):
    """The offer names the call, never what is stored for it; a second press finds it closed."""
    task = _call(db, user, "call-task", "create_local_task", {"title": "Call the bank"})

    offered = client.get("/api/tool-undos").json()
    assert [(row["call_id"], row["tool_name"], row["kind"]) for row in offered] == [
        ("call-task", "create_local_task", "task_created")
    ]
    assert "payload" not in offered[0]

    undone = client.post("/api/tool-undos/call-task")

    assert undone.status_code == 200 and undone.json()["undone_at"]
    assert db.query(models.PlannerTask).filter_by(id=task["id"]).count() == 0
    assert client.get("/api/tool-undos").json() == []
    assert client.post("/api/tool-undos/call-task").status_code == 410


def test_a_remembered_fact_is_forgotten_again(client, db, user):
    """The inverse of remembering is forgetting that one fact."""
    fact = _call(db, user, "call-fact", "add_memory_fact", {"summary": "Prefers tea", "detail": "Said so."})
    assert db.query(models.AgentMemoryFact).filter_by(id=fact["id"]).count() == 1

    assert client.post("/api/tool-undos/call-fact").status_code == 200

    assert db.query(models.AgentMemoryFact).filter_by(id=fact["id"]).count() == 0


def test_repeating_a_fact_janus_already_knew_offers_no_undo(client, db, user):
    """The call refreshed an older fact; taking it back must not delete what was known before."""
    known = _call(db, user, "call-first", "add_memory_fact", {"summary": "Prefers tea"})
    db.query(models.ToolUndo).delete()
    db.commit()

    again = _call(db, user, "call-again", "add_memory_fact", {"summary": "prefers tea", "detail": "Said so again."})

    assert again["id"] == known["id"]
    assert client.get("/api/tool-undos").json() == []
    assert client.post("/api/tool-undos/call-again").status_code == 404
    assert db.query(models.AgentMemoryFact).filter_by(id=known["id"]).count() == 1


def test_a_filed_mail_gets_its_old_label_back_and_the_learned_rule_goes(client, db, user):
    """A relabel also teaches a rule: left behind, it would file the next mail of that sender the same way."""
    mail = _mail(db, user)

    _call(db, user, "call-mail", "relabel_email", {"email_id": mail.id, "priority": "ignore"})
    db.refresh(mail)
    assert mail.priority == models.Priority.IGNORE and mail.is_read
    assert db.query(models.Rule).filter_by(user_id=user.id).count() == 1

    assert client.post("/api/tool-undos/call-mail").status_code == 200

    db.refresh(mail)
    assert mail.priority == models.Priority.DIGEST
    assert mail.reasoning == "Looks like a newsletter."
    assert mail.classification_confidence == models.ConfidenceLevel.HIGH
    assert mail.is_read is False and mail.corrected_at is None and mail.corrected_from is None
    assert db.query(models.Rule).filter_by(user_id=user.id).count() == 0


def test_a_rule_the_relabel_changed_is_put_back_not_deleted(client, db, user):
    """An older rule the correction re-pointed belongs to the user: it gets its old label back."""
    mail = _mail(db, user)
    _call(db, user, "first", "relabel_email", {"email_id": mail.id, "priority": "ignore"})
    rule = db.query(models.Rule).filter_by(user_id=user.id).one()
    name, order = rule.name, rule.order

    _call(db, user, "second", "relabel_emails_batch", {"email_ids": [mail.id], "priority": "spam"})
    db.refresh(rule)
    assert rule.priority == models.Priority.SPAM

    assert client.post("/api/tool-undos/second").status_code == 200

    db.refresh(rule)
    db.refresh(mail)
    assert (rule.priority, rule.name, rule.order, rule.is_active) == (models.Priority.IGNORE, name, order, True)
    assert mail.priority == models.Priority.IGNORE


def test_a_relabel_that_changes_nothing_offers_nothing(client, db, user):
    """There is nothing to take back."""
    mail = _mail(db, user)
    _call(db, user, "same", "relabel_email", {"email_id": mail.id, "priority": "digest"})
    assert client.get("/api/tool-undos").json() == []


def _calendar_tools(db, owner):
    return {tool.name: tool for tool in calendar_toolbox.build_calendar_write_tools(ToolContext(db=db, user=owner))}


def test_a_changed_event_is_put_back_as_google_had_it(db, google):
    """Also what the change cleared comes back, and an all-day event loses the clock time it was given."""
    owner = _owner(db, MAY_WRITE)
    row = _stored(db, owner)
    before = {
        "id": "abc",
        "summary": "Dentist",
        "location": "Main St 1",
        "start": {"date": "2027-03-05"},
        "end": {"date": "2027-03-06"},
    }
    moved = _event("abc", "2027-03-06T09:00:00+01:00", "2027-03-06T10:00:00+01:00", summary="Dr. Who")
    requests = google((200, before), BERLIN, (200, before), (200, moved), (200, before))

    with tool_call_scope.during_call("call-event"):
        _calendar_tools(db, owner)["update_calendar_event"].invoke(
            {"event_id": row.id, "current_title": "Dentist", "title": "Dr. Who", "start": "2027-03-06T09:00"}
        )
    db.refresh(row)
    assert row.summary == "Dr. Who"

    tool_undo.undo(db, owner, "call-event", INVERSES)

    uri, method, body, _headers = requests[4]
    assert method == "PATCH" and urlsplit(uri).path.endswith("/calendars/primary/events/abc")
    assert json.loads(body) == {
        "summary": "Dentist",
        "location": "Main St 1",
        "description": "",
        "start": {"date": "2027-03-05", "dateTime": None, "timeZone": None},
        "end": {"date": "2027-03-06", "dateTime": None, "timeZone": None},
    }
    db.refresh(row)
    assert row.summary == "Dentist"


def test_an_undo_google_refuses_can_be_tried_again(db, google):
    """A failed inverse releases its claim, so the button works again."""
    owner = _owner(db, MAY_WRITE)
    row = _stored(db, owner)
    current = _event("abc")
    google((200, current), (200, _event("abc", summary="Dr. Who")), (403, {"error": {"message": "no"}}), (200, current))
    with tool_call_scope.during_call("call-event"):
        _calendar_tools(db, owner)["update_calendar_event"].invoke(
            {"event_id": row.id, "current_title": "Dentist", "title": "Dr. Who"}
        )

    with pytest.raises(tool_undo.UndoFailedError):
        tool_undo.undo(db, owner, "call-event", INVERSES)
    assert [offer.call_id for offer in tool_undo.open_for(db, owner.id)] == ["call-event"]

    assert tool_undo.undo(db, owner, "call-event", INVERSES).undone_at is not None
    db.refresh(row)
    assert row.summary == "Dentist"


def test_a_failed_undo_answers_conflict(client, db, user, monkeypatch):
    """The page learns why, and the offer stays open."""
    _call(db, user, "call-task", "create_local_task", {"title": "Call the bank"})

    def refuse(*_args):
        raise tool_undo.UndoFailedError("the task list refused")

    monkeypatch.setitem(INVERSES, tool_undo.TASK_CREATED, refuse)

    response = client.post("/api/tool-undos/call-task")

    assert response.status_code == 409 and "the task list refused" in response.json()["detail"]
    assert len(client.get("/api/tool-undos").json()) == 1


def test_after_ten_minutes_the_call_stays(client, db, user):
    """The window is ten minutes; after it nothing is listed and nothing is undone."""
    task = _call(db, user, "call-task", "create_local_task", {"title": "Call the bank"})
    offer = db.query(models.ToolUndo).one()
    assert offer.expires_at - offer.created_at == timedelta(minutes=10)
    offer.expires_at = datetime(2020, 1, 1)
    db.commit()

    assert client.get("/api/tool-undos").json() == []
    assert client.post("/api/tool-undos/call-task").status_code == 410
    assert db.query(models.PlannerTask).filter_by(id=task["id"]).count() == 1


def test_nobody_undoes_another_users_call(client, db, user):
    """Another user's call looks exactly like one that does not exist."""
    other = models.User(username="other", hashed_password=security.security_service.get_password_hash("pw"))
    db.add(other)
    db.commit()
    task = _call(db, other, "theirs", "create_local_task", {"title": "Theirs"})

    assert client.get("/api/tool-undos").json() == []
    assert client.post("/api/tool-undos/theirs").status_code == 404
    assert client.post("/api/tool-undos/unknown").status_code == 404
    assert db.query(models.PlannerTask).filter_by(id=task["id"]).count() == 1


def test_a_run_without_the_user_offers_no_undo(db, user):
    """Nobody looks at a tool line there, and no call id names one."""
    tools = {tool.name: tool for tool in build_tool_set(db, user)}
    tools["create_local_task"].invoke({"title": "Call the bank"})
    assert db.query(models.ToolUndo).count() == 0


def test_the_conversation_hears_of_an_undo_once(db, user):
    """Otherwise the model would still believe the task exists, or create it again."""
    conversation = models.Conversation(user_id=user.id, title="Chat")
    db.add(conversation)
    db.commit()
    tools = {tool.name: tool for tool in build_tool_set(db, user, conversation_id=conversation.id)}
    with tool_call_scope.during_call("call-task"):
        tools["create_local_task"].invoke({"title": "Call the bank"})
    assert tool_undo.with_outcomes(db, conversation.id, "And now?") == "And now?"

    tool_undo.undo(db, user, "call-task", INVERSES)

    told = tool_undo.with_outcomes(db, conversation.id, "And now?")
    assert "create_local_task (the task is deleted)" in told and told.endswith("\n\nAnd now?")
    assert tool_undo.with_outcomes(db, conversation.id, "And now?") == "And now?"


def test_offers_go_with_their_user(db, user):
    """A deleted user leaves no offer a later user could inherit."""
    _call(db, user, "call-task", "create_local_task", {"title": "Call the bank"})
    delete_user(db, user)
    assert db.query(models.ToolUndo).count() == 0


class _Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_the_chat_names_each_call_by_the_id_of_its_tool_line():
    """The tool runs on a worker thread and must still see the id its events carry."""

    @tool
    def which() -> str:
        """Says which call runs."""
        return str(tool_call_scope.current())

    asks = AIMessage(content="", tool_calls=[{"name": "which", "args": {}, "id": "a"}])
    loop = AgentLoop(_Scripted(responses=[asks, AIMessage(content="done")]), [which], AGENT_PROMPT, max_steps=3)

    async def collect():
        inputs = {"input": [HumanMessage(content="go")], "history": [], "system_prompt": "sys"}
        return [event async for event in loop.astream_events(inputs, version="v2")]

    ended = next(event for event in asyncio.run(collect()) if event["event"] == "on_tool_end")

    assert ended["data"]["output"] == ended["run_id"]
    assert tool_call_scope.current() is None
