"""The golden path, end to end: important mail, proposed follow-up, approval, send, the check days later, result.

Everything between the steps is the real thing: the template, the approval, the worker, the tools of the run, the
conversation Janus starts, the chat turn, the mail card, the sender and the Sent record. Only the model (scripted)
and the SMTP server (recorded) are stand-ins, and the clock is moved by changing the stored send time.
"""

import json
import smtplib
from datetime import timedelta

import pytest
from thread_fixtures import model as model  # noqa: PLC0414  (fixture)
from thread_fixtures import say
from thread_fixtures import user as user  # noqa: PLC0414  (fixture)

from janus import models, security
from janus import trigger_definition_service as definitions
from janus.agent_task_runner import AgentTaskRun, AgentToolCall
from janus.time_utils import to_naive_utc, utcnow
from janus.trigger_runtime import build_runtime_trigger_handler
from janus.trigger_service import DurableTriggerWorker, enqueue_trigger

pytestmark = pytest.mark.usefixtures("file_database")

TEMPLATES = "/api/runtime/automation-templates"
DEFINITIONS = "/api/runtime/definitions"
TITLE = "Mail waiting for an answer"
REPLY = "Friday works for me. Can you send the contract before?"


def _read(answer: str) -> dict:
    """What a tool of the run said: mail tools answer as marked, untrusted text around their JSON."""
    assert answer.startswith("<untrusted_tool_output"), answer
    return json.loads(answer.split("\n", 1)[1].rsplit("\n", 1)[0])


class _Run:
    """Stands in for the model of an unattended run: it follows the template's objective with the run's own tools."""

    def __init__(self) -> None:
        self.waiting: list[dict] = []
        self.tools: list[set[str]] = []

    def __call__(self, db, system_prompt, tools, objective) -> AgentTaskRun:
        by_name = {tool.name: tool for tool in tools}
        self.tools.append(set(by_name))
        assert "list_waiting_mail" in objective
        waiting = _read(by_name["list_waiting_mail"].invoke({}))
        self.waiting.append(waiting)
        calls = [AgentToolCall(tool="list_waiting_mail", result=json.dumps(waiting))]
        if not waiting["for_me"] and not waiting["for_them"]:
            return AgentTaskRun(output="No mail waits for an answer.", tool_calls=tuple(calls))
        lines = []
        for mail in waiting["for_me"]:
            detail = _read(by_name["get_email_detail"].invoke({"email_id": mail["id"]}))
            calls.append(AgentToolCall(tool="get_email_detail", result=json.dumps(detail, default=str)))
            lines.append(f"- Mail {mail['id']} from Ada: she asks about Friday. Suggested answer: confirm.")
        for mail in waiting["for_them"]:
            lines.append(f"- No answer yet to your mail '{mail['subject']}'. Suggested: a short reminder.")
        started = by_name["start_conversation"].invoke(
            {"title": TITLE, "message": "\n".join(lines), "options": ["Draft the replies", "Not now"]}
        )
        calls.append(AgentToolCall(tool="start_conversation", result=json.dumps(started, default=str)))
        return AgentTaskRun(output=f"{len(lines)} waiting; asked the user.", tool_calls=tuple(calls))


@pytest.fixture
def outbox(monkeypatch):
    """The mails the SMTP server was handed."""
    sent: list = []

    class Server:
        def __init__(self, host, port, timeout=None):
            self.host = host

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, username, password):
            pass

        def send_message(self, message, from_addr=None, to_addrs=None):
            sent.append((message, to_addrs))

    monkeypatch.setattr(smtplib, "SMTP", Server)
    return sent


def _work(testing_session_local, run: _Run) -> None:
    DurableTriggerWorker(
        testing_session_local, build_runtime_trigger_handler(testing_session_local, task_executor=run)
    ).run_once()


def _scheduled(db, automation: models.TriggerDefinition, key: str) -> models.RuntimeTrigger:
    """Queue the next morning's run the way the scheduler does."""
    envelope = definitions.build_definition_envelope(
        automation, occurrence_key=key, kind=definitions.TriggerKind.SCHEDULED, source="test"
    )
    record, _ = enqueue_trigger(db, envelope, definition_id=automation.id)
    return record


def _threads(db, owner) -> list[models.Conversation]:
    db.expire_all()
    rows = db.query(models.Conversation).filter(
        models.Conversation.user_id == owner.id, models.Conversation.parent_id.is_not(None)
    )
    return rows.order_by(models.Conversation.id).all()


def test_important_mail_is_followed_up_answered_checked_and_recorded(
    client, db, testing_session_local, user, model, outbox
):
    """No step in between is done by hand except the two the user owns: approving the automation and the reply."""
    # An important mail arrives and is marked as needing an answer.
    account = models.EmailAccount(
        name="Work",
        email="me@work.example",
        username="me@work.example",
        imap_server="imap.work.example",
        password=security.security_service.encrypt("pw"),
        user_id=user.id,
        is_active=True,
    )
    db.add(account)
    db.flush()
    asked = models.EmailRecord(
        account_id=account.id,
        message_id="<q1@ada.example>",
        conversation_key="q1@ada.example",
        subject="Contract on Friday?",
        sender="Ada <ada@ada.example>",
        snippet="Can we sign on Friday?",
        priority=models.Priority.IMPORTANT,
        needs_reply=True,
        received_at=to_naive_utc(utcnow()) - timedelta(hours=2),
    )
    db.add(asked)
    db.commit()

    # The user starts from the template and approves it: from here the automation is theirs.
    automation_id = client.post(f"{TEMPLATES}/unanswered-mail", json={"timezone": "UTC"}).json()["id"]
    assert client.post(f"{DEFINITIONS}/{automation_id}/approve", json={"enable": True}).status_code == 200
    automation = db.get(models.TriggerDefinition, automation_id)

    # The morning run finds the mail and proposes the follow-up in a conversation of its own.
    run = _Run()
    first = _scheduled(db, automation, "day-1")
    _work(testing_session_local, run)
    db.refresh(first)
    assert first.status == "completed", first.last_error
    assert first.output == "1 waiting; asked the user."
    assert {"list_waiting_mail", "get_email_detail", "start_conversation"} <= run.tools[0]
    assert not {"send_email", "relabel_email", "render_ui"} & run.tools[0]  # the run itself can send nothing
    assert [mail["id"] for mail in run.waiting[0]["for_me"]] == [asked.id]
    assert outbox == []
    (proposal,) = _threads(db, user)
    assert proposal.title == TITLE and proposal.unread
    (question,) = proposal.messages[0].ui_blocks
    assert question.payload["options"] == ["Draft the replies", "Not now"]

    # The user presses the button; Janus drafts the reply on a mail card in that chat.
    settled = client.post(
        f"/api/conversations/{proposal.id}/ui-blocks/{question.payload['id']}/answer", json={"option": 0}
    )
    assert settled.status_code == 200
    model.calls["Draft the replies"] = [
        ("render_ui", {"block": {"type": "mail", "email_id": asked.id, "draft": "Friday works for me."}})
    ]
    say(client, proposal.id, "Draft the replies")
    db.expire_all()
    cards = [
        block
        for message in db.get(models.Conversation, proposal.id).messages
        for block in message.ui_blocks
        if block.block_type == "mail"
    ]
    (card,) = cards
    assert card.payload["mail"]["reply_to"] == "ada@ada.example"  # from the mailbox, not from the model
    assert outbox == []  # a draft is not a send

    # The user approves by pressing Send reply, with their own last words.
    sent = client.post(f"/api/conversations/{proposal.id}/ui-blocks/{card.block_id}/mail", json={"reply": REPLY})
    assert sent.status_code == 200
    ((message, recipients),) = outbox
    assert recipients == ["ada@ada.example"] and message["Subject"] == "Re: Contract on Friday?"
    assert message["In-Reply-To"] == "<q1@ada.example>" and REPLY in message.get_content()
    db.refresh(asked)
    assert asked.needs_reply is False
    kept = db.query(models.SentMail).one()
    assert kept.asks and kept.conversation_key == "q1@ada.example"

    # Next morning nothing waits: the mail is answered, and the question is too fresh to chase.
    second = _scheduled(db, automation, "day-2")
    _work(testing_session_local, run)
    db.refresh(second)
    assert second.output == "No mail waits for an answer."
    assert len(_threads(db, user)) == 1

    # Three days later there is still no answer: the run notices and proposes a reminder.
    kept.sent_at = kept.sent_at - timedelta(days=3)
    asked.received_at = asked.received_at - timedelta(days=3)  # the clock moves for the whole conversation
    db.commit()
    third = _scheduled(db, automation, "day-5")
    _work(testing_session_local, run)
    db.refresh(third)
    assert third.status == "completed" and third.output == "1 waiting; asked the user."
    assert run.waiting[2]["for_me"] == []
    assert [mail["subject"] for mail in run.waiting[2]["for_them"]] == ["Re: Contract on Friday?"]
    reminder = _threads(db, user)[1]
    assert "No answer yet to your mail 'Re: Contract on Friday?'" in reminder.messages[0].content

    # Ada answers: the matter is closed, and the next run records that nothing waits.
    db.add(
        models.EmailRecord(
            account_id=account.id,
            message_id="<a1@ada.example>",
            conversation_key="q1@ada.example",
            subject="Re: Contract on Friday?",
            sender="Ada <ada@ada.example>",
            snippet="Contract attached.",
            priority=models.Priority.IMPORTANT,
            received_at=to_naive_utc(utcnow()),
        )
    )
    db.commit()
    fourth = _scheduled(db, automation, "day-6")
    _work(testing_session_local, run)
    db.refresh(fourth)
    assert fourth.output == "No mail waits for an answer."
    assert len(_threads(db, user)) == 2

    # Every step left a record: four runs with their results, each tied to the automation.
    history = client.get("/api/runtime/triggers/", params={"definition_id": automation_id}).json()
    outputs = sorted(item["output"] for item in history["items"])
    assert outputs == sorted(
        ["1 waiting; asked the user.", "No mail waits for an answer."] * 2,
    )
