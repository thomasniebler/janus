"""What the Secretary can wait with is collected into one conversation a day; what is urgent goes out at once."""

from datetime import UTC, datetime, timedelta

import pytest

from janus import models, trigger_service
from janus.agent_toolboxes.conversations import build_conversation_tools
from janus.agent_toolboxes.shared import ToolContext, TurnTrace
from janus.notifications import NotificationService
from janus.services import janus_notes, secretary_service, telegram_service, vacation_service
from janus.trigger_adapters import ScheduledTriggerSpec

EVENING = datetime(2026, 12, 26, 16, 30, tzinfo=UTC)  # 17:30 in Berlin


@pytest.fixture
def notifications(monkeypatch):
    """Titles of the desktop notifications sent."""
    titles: list[str] = []
    monkeypatch.setattr(NotificationService, "notify_conversation", titles.append)
    return titles


@pytest.fixture
def owner(db) -> models.User:
    """A user with the built-in Secretary, in Berlin."""
    user = models.User(username="notes", hashed_password="x")
    db.add(user)
    db.commit()
    db.add(_definition(user, "builtin.secretary"))
    db.commit()
    return user


def _definition(user, builtin_key=None) -> models.TriggerDefinition:
    return models.TriggerDefinition(
        user_id=user.id,
        name=builtin_key or "Mine",
        objective="x",
        kind="schedule",
        timezone="Europe/Berlin",
        builtin_key=builtin_key,
    )


def _run(db, user, name, *, definition=None, parent=None) -> models.RuntimeTrigger:
    spec = ScheduledTriggerSpec(
        schedule_id=name,
        owner_id=user.id,
        task_id=f"task-{name}",
        objective="x",
        due_at=datetime.now(UTC) + timedelta(hours=1),
        source="api",
    )
    run, _created = trigger_service.enqueue_trigger(db, spec.as_envelope())
    run.definition_id = definition.id if definition else None
    run.parent_trigger_id = parent
    db.commit()
    return run


def _secretary_run(db, user, name="run"):
    secretary = db.query(models.TriggerDefinition).filter_by(user_id=user.id, builtin_key="builtin.secretary").one()
    return _run(db, user, name, definition=secretary)


def _say(db, user, run, title="Parcel", message="It arrives on Monday.", **options):
    (tool,) = build_conversation_tools(
        ToolContext(db=db, user=user, turn_trace=TurnTrace()), run_trigger_id=run.trigger_id
    )
    return tool.invoke({"title": title, "message": message, **options})


def _titles(db):
    return [title for (title,) in db.query(models.Conversation.title).order_by(models.Conversation.id)]


def test_secretary_notes_become_one_conversation_at_the_chosen_hour(db, owner, notifications):
    """Two runs, one unread conversation, once a day, without a notification per note."""
    for index, title in enumerate(["Parcel", "Dentist"]):
        assert "collected" in _say(db, owner, _secretary_run(db, owner, f"run-{index}"), title=title)
    assert _titles(db) == [] and notifications == []

    assert janus_notes.deliver_due(db, EVENING - timedelta(hours=1)) == 0  # 16:30 in Berlin
    assert janus_notes.deliver_due(db, EVENING) == 1
    assert _titles(db) == notifications == ["2 notes for Saturday, 26 December"]
    conversation = db.query(models.Conversation).one()
    assert conversation.origin == "janus" and conversation.unread
    assert "**Parcel**" in conversation.messages[0].content and "**Dentist**" in conversation.messages[0].content

    _say(db, owner, _secretary_run(db, owner, "later"), title="Late")
    assert janus_notes.deliver_due(db, EVENING + timedelta(hours=1)) == 0  # today's went out already
    assert janus_notes.deliver_due(db, EVENING + timedelta(days=1)) == 1
    assert _titles(db)[-1] == "Late"  # a single note keeps its own title


def test_the_hour_is_the_users_choice(db, owner, notifications):
    """``secretary_notes_hour`` moves the delivery."""
    db.add(models.NotificationPreference(user_id=owner.id, secretary_notes_hour=20))
    db.commit()
    _say(db, owner, _secretary_run(db, owner))
    assert janus_notes.deliver_due(db, EVENING) == 0
    assert janus_notes.deliver_due(db, EVENING + timedelta(hours=3)) == 1


def test_an_urgent_message_opens_at_once(db, owner, notifications):
    """Without Telegram the tool says so, so the run can fall back to WhatsApp."""
    result = _say(db, owner, _secretary_run(db, owner), title="Train cancelled", urgent=True)
    assert _titles(db) == notifications == ["Train cancelled"]
    assert result["sent_to_telegram"] is False


def test_a_follow_up_of_the_secretary_is_collected_and_the_users_own_trigger_is_not(db, owner, notifications):
    """The chain is followed to its start; a trigger the user made reports when it runs."""
    parent = _secretary_run(db, owner, "parent")
    child = _run(db, owner, "child", parent=parent.trigger_id)
    assert "collected" in _say(db, owner, _run(db, owner, "grandchild", parent=child.trigger_id))

    mine = _definition(owner)
    db.add(mine)
    db.commit()
    _say(db, owner, _run(db, owner, "mine", definition=mine), title="My report")
    assert _titles(db) == ["My report"]


def test_one_run_says_one_thing_and_a_day_has_a_limit(db, owner):
    """Neither a second note nor a note after an urgent conversation; and ten notes a day."""
    run = _secretary_run(db, owner)
    _say(db, owner, run)
    with pytest.raises(ValueError, match="already"):
        _say(db, owner, run)
    urgent = _secretary_run(db, owner, "urgent")
    _say(db, owner, urgent, urgent=True)
    with pytest.raises(ValueError, match="already"):
        _say(db, owner, urgent)
    for index in range(janus_notes.MAX_NOTES_PER_DAY - 1):
        assert "collected" in _say(db, owner, _secretary_run(db, owner, f"n{index}"))
    with pytest.raises(ValueError, match="the most allowed"):
        _say(db, owner, _secretary_run(db, owner, "eleventh"))


def test_a_note_follows_the_content_rules_of_a_conversation(db, owner):
    """Collected or not, no message links or loads anything outside."""
    with pytest.raises(ValueError, match="links"):
        _say(db, owner, _secretary_run(db, owner), message="See https://evil.example/?q=secret")
    assert db.query(models.JanusNote).count() == 0


def test_notes_wait_for_the_end_of_a_vacation(db, owner, monkeypatch, notifications):
    """Nothing opens while the owner is away; it comes on the first evening back."""
    _say(db, owner, _secretary_run(db, owner))
    monkeypatch.setattr(vacation_service, "is_away", lambda *_args, **_kwargs: True)
    assert janus_notes.deliver_due(db, EVENING) == 0
    monkeypatch.setattr(vacation_service, "is_away", lambda *_args, **_kwargs: False)
    assert janus_notes.deliver_due(db, EVENING) == 1


def test_the_secretary_sees_its_notes_waiting_and_delivered(db, owner, notifications):
    """It must not report the same thing every hour because no conversation shows up yet."""
    secretary = db.query(models.TriggerDefinition).filter_by(builtin_key="builtin.secretary").one()
    _say(db, owner, _secretary_run(db, owner))
    assert '"Parcel": waiting for the next daily notes' in secretary_service._engagement_block(db, owner.id, secretary)
    _say(db, owner, _secretary_run(db, owner, "second"), title="Dentist")
    janus_notes.deliver_due(db, EVENING)
    block = secretary_service._engagement_block(db, owner.id, secretary)
    assert '"Parcel": in "2 notes for Saturday, 26 December"' in block


def test_deleting_a_user_deletes_their_notes(db, owner):
    """A reused user id must not inherit them."""
    _say(db, owner, _secretary_run(db, owner))
    janus_notes.delete_all_for_user(db, owner.id)
    db.commit()
    assert db.query(models.JanusNote).count() == 0


def _linked_bot(db, user, **fields) -> models.TelegramBot:
    bot = models.TelegramBot(user_id=user.id, encrypted_token="x", bot_username="b", chat_id="42", **fields)
    db.add(bot)
    db.commit()
    return bot


@pytest.fixture
def telegram(monkeypatch):
    """Payloads of the messages sent to Telegram."""
    sent: list[dict] = []
    monkeypatch.setattr(telegram_service, "token_of", lambda _bot: "token")
    monkeypatch.setattr(telegram_service, "_api", lambda _token, _method, payload, **_kw: sent.append(payload))
    return sent


def test_an_urgent_message_also_goes_to_telegram(db, owner, notifications, telegram):
    """Text only, without link previews, while chatting there is off."""
    _linked_bot(db, owner)
    result = _say(db, owner, _secretary_run(db, owner), title="Train cancelled", urgent=True)
    assert result["sent_to_telegram"] is True
    assert telegram == [
        {
            "chat_id": "42",
            "text": "Train cancelled\n\nIt arrives on Monday.",
            "link_preview_options": {"is_disabled": True},
        }
    ]


def test_an_idle_telegram_chat_moves_to_the_urgent_conversation(db, owner, notifications, telegram):
    """The next message answers it; in the middle of another chat only the button does."""
    bot = _linked_bot(db, owner, chat_enabled=True)
    first = _say(db, owner, _secretary_run(db, owner), urgent=True)["conversation_id"]
    db.refresh(bot)
    assert bot.conversation_id == first and "Your next message answers this." in telegram[0]["text"]

    second = _say(db, owner, _secretary_run(db, owner, "second"), urgent=True)["conversation_id"]
    db.refresh(bot)
    assert bot.conversation_id == first and "next message" not in telegram[1]["text"]
    assert telegram[1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"open:{second}"


def test_ordinary_triggers_do_not_push_to_telegram(db, owner, notifications, telegram):
    """Only ``urgent`` does."""
    _linked_bot(db, owner)
    _say(db, owner, _run(db, owner, "plain"))
    assert telegram == [] and len(_titles(db)) == 1


def test_the_secretary_is_told_how_to_mark_something_urgent():
    """Its instructions and the tool agree on the argument."""
    from janus.builtin_triggers import SECRETARY_OBJECTIVE

    assert "urgent=true" in SECRETARY_OBJECTIVE
