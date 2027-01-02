"""Ready-made automations: what is offered, that using one only suggests, and the tool the mail template reads."""

from datetime import timedelta

import pytest
from thread_fixtures import user as user  # noqa: PLC0414  (fixture)

from janus import automation_templates, models, tool_policy, trigger_approval, trigger_events
from janus.agent_tools import DEFAULT_TOOL_REGISTRY, build_tool_set
from janus.time_utils import to_naive_utc, utcnow

TEMPLATES = "/api/runtime/automation-templates"
DEFINITIONS = "/api/runtime/definitions"


def _mailbox(db, owner) -> models.EmailAccount:
    account = models.EmailAccount(name=f"box-{owner.id}", email="me@example.com", password="x", user_id=owner.id)
    db.add(account)
    db.commit()
    return account


@pytest.mark.parametrize("template", automation_templates.TEMPLATES, ids=lambda template: template.id)
def test_every_template_is_a_valid_automation_no_run_could_not_use(template):
    """A template with an unknown tool, a locked tool or a retired event would be a card that can never work."""
    entries = {entry.id for entry in DEFAULT_TOOL_REGISTRY.entries()}
    events = {event["event_type"] for group in trigger_events.catalog() for event in group["events"]}

    values = automation_templates._values(template, "Europe/Berlin")

    assert set(values["tool_ids"]) <= entries
    assert not set(values["tool_ids"]) & set(tool_policy.LOCKED_UNATTENDED)
    assert values["event_type"] is None or values["event_type"] in events
    assert len(template.summary) <= 2000 and len(template.objective) <= 4000
    # Nothing a template ships with sends, deletes or changes outside Janus.
    assert not {"mail.send", "calendar.write", "whatsapp.send", "planner.local.write"} & set(values["tool_ids"])


def test_template_ids_are_unique():
    """The id is how a user's automation remembers where it came from."""
    ids = [template.id for template in automation_templates.TEMPLATES]
    assert len(ids) == len(set(ids))


def test_only_templates_whose_services_are_connected_are_offered(client, db, user):
    """Without a mailbox there is no mail template: it could only fail."""
    assert "unanswered-mail" not in [row["id"] for row in client.get(TEMPLATES).json()]

    _mailbox(db, user)

    offered = {row["id"]: row for row in client.get(TEMPLATES).json()}
    mail = offered["unanswered-mail"]
    assert [tool["id"] for tool in mail["tools"]] == ["core", "mail", "memory", "conversations.start"]
    assert all(tool["name"] for tool in mail["tools"])
    assert mail["definition_id"] is None and mail["status"] is None
    assert mail["schedule"] == {"type": "daily", "time": "08:00", "days": [0, 1, 2, 3, 4]}
    assert client.post(f"{TEMPLATES}/tomorrows-meetings").status_code == 404  # no calendar connected
    assert client.post(f"{TEMPLATES}/no-such-template").status_code == 404


def test_using_a_template_only_suggests_the_automation(client, db, user):
    """It is saved disabled, shows up for review with its source, and cannot run before the user approved it."""
    _mailbox(db, user)

    created = client.post(f"{TEMPLATES}/unanswered-mail", json={"timezone": "Europe/Berlin"})

    assert created.status_code == 201
    row = db.get(models.TriggerDefinition, created.json()["id"])
    assert (row.enabled, row.next_run_at, row.proposal_status) == (False, None, "proposed")
    assert row.timezone == "Europe/Berlin" and not trigger_approval.is_runnable(row)
    assert row.id not in [item["id"] for item in client.get(f"{DEFINITIONS}/").json()]
    [card] = client.get(f"{DEFINITIONS}/proposals", params={"status": "proposed"}).json()
    assert card["template"] == "unanswered-mail" and card["untrusted_context"] == []
    assert card["proposal_rationale"].startswith("Every weekday morning")
    assert client.post(f"{DEFINITIONS}/{row.id}/run").status_code in (404, 409, 422)


def test_a_template_in_use_is_not_added_twice_and_says_where_it_is(client, db, user):
    """Open or approved, the list points at the user's automation instead of making another."""
    _mailbox(db, user)
    first = client.post(f"{TEMPLATES}/unanswered-mail").json()["id"]

    again = client.post(f"{TEMPLATES}/unanswered-mail")

    assert again.status_code == 409 and f"#{first}" in again.json()["detail"]
    offered = {row["id"]: row for row in client.get(TEMPLATES).json()}
    assert (offered["unanswered-mail"]["definition_id"], offered["unanswered-mail"]["status"]) == (first, "proposed")

    approved = client.post(f"{DEFINITIONS}/{first}/approve", json={"enable": True})

    assert approved.status_code == 200 and approved.json()["enabled"] is True
    assert approved.json()["next_run_at"] is not None
    offered = {row["id"]: row for row in client.get(TEMPLATES).json()}
    assert offered["unanswered-mail"]["status"] == "approved"


def test_a_rejected_template_can_be_used_again(client, db, user):
    """The user chose it themselves, so a rejection does not lock it away as it does for Janus's own drafts."""
    _mailbox(db, user)
    first = client.post(f"{TEMPLATES}/unanswered-mail").json()["id"]
    assert client.post(f"{DEFINITIONS}/{first}/reject", json={"reason": "not now"}).status_code == 200

    again = client.post(f"{TEMPLATES}/unanswered-mail")

    assert again.status_code == 201 and again.json()["id"] != first


def test_a_tool_that_is_off_for_unattended_runs_is_marked_for_the_card(client, db, user):
    """The card asks for it by hand; the template does not switch anything on."""
    _mailbox(db, user)
    entry = next(entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id == "memory")
    tool_policy.update_policy(db, user.id, "memory", unattended_allowed=False, entry=entry)

    offered = {row["id"]: row for row in client.get(TEMPLATES).json()}
    allowed = {tool["id"]: tool["allowed"] for tool in offered["unanswered-mail"]["tools"]}
    assert allowed["memory"] is False and allowed["mail"] is True
    client.post(f"{TEMPLATES}/unanswered-mail")
    [card] = client.get(f"{DEFINITIONS}/proposals", params={"status": "proposed"}).json()
    assert card["blocked_tool_ids"] == ["memory"]


def test_list_waiting_mail_names_both_directions(db, user):
    """What the user owes, and what the user asked and nobody answered for two days."""
    account = _mailbox(db, user)
    now = to_naive_utc(utcnow())
    db.add_all(
        [
            models.EmailRecord(
                account_id=account.id,
                message_id="in-1",
                subject="Offer until Friday",
                sender="Ada <ada@example.com>",
                snippet="Can you confirm?",
                priority=models.Priority.IMPORTANT,
                needs_reply=True,
                received_at=now - timedelta(days=1),
            ),
            models.EmailRecord(
                account_id=account.id,
                message_id="in-2",
                subject="Newsletter",
                sender="news@example.com",
                snippet="Hello",
                priority=models.Priority.DIGEST,
                received_at=now - timedelta(days=1),
            ),
            models.SentMail(
                account_id=account.id,
                message_id="out-1",
                conversation_key="k-1",
                recipients="bob@example.com",
                subject="Invoice 12",
                snippet="Did you get it?",
                sent_at=now - timedelta(days=3),
                asks=True,
            ),
            models.SentMail(
                account_id=account.id,
                message_id="out-2",
                conversation_key="k-2",
                recipients="eve@example.com",
                subject="Just sent",
                snippet="Any news?",
                sent_at=now - timedelta(hours=3),
                asks=True,
            ),
        ]
    )
    db.commit()
    tools = {tool.name: tool for tool in build_tool_set(db, user)}

    waiting = tools["list_waiting_mail"].invoke({})

    assert [(mail["subject"], mail["priority"]) for mail in waiting["for_me"]] == [("Offer until Friday", "important")]
    assert [mail["subject"] for mail in waiting["for_them"]] == ["Invoice 12"]
    assert waiting["for_them"][0]["recipients"] == "bob@example.com"
