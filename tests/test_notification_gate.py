"""The notification gate: quiet hours, the day's limit and urgency hold for every channel to the owner."""

from __future__ import annotations

import inspect
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from janus import builtin_triggers, models
from janus import trigger_definition_service as definitions
from janus.agent_toolboxes import telegram as telegram_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_toolboxes.whatsapp import build_whatsapp_notify_tools
from janus.services import notification_gate as gate
from janus.services import push_preferences, telegram_held, telegram_service, user_deletion, waiting_list, web_push
from janus.services.push_subscription_service import PushSubscriptionService
from janus.workers import whatsapp as whatsapp_worker

SOURCE = Path(__file__).resolve().parents[1] / "src" / "janus"
NOON = datetime(2027, 3, 1, 12, 0)
NIGHT = datetime(2027, 3, 1, 23, 30)
MORNING = datetime(2027, 3, 2, 7, 5)


@pytest.fixture
def user(db) -> models.User:
    """The owner."""
    record = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(record)
    db.commit()
    return record


@pytest.fixture
def clock(monkeypatch):
    """Set the hour the gate reads."""

    def at(moment: datetime) -> None:
        monkeypatch.setattr(gate, "utcnow", lambda: moment.replace(tzinfo=UTC))

    at(NOON)
    return at


@pytest.fixture
def telegram(db, user, monkeypatch) -> list[str]:
    """A linked bot whose messages are captured."""
    sent: list[str] = []
    db.add(
        models.TelegramBot(user_id=user.id, encrypted_token="t", bot_username="janus_bot", enabled=True, chat_id="4242")
    )
    db.commit()
    monkeypatch.setattr(telegram_service, "send_text", lambda _bot, text, _buttons=None: sent.append(text))
    return sent


def _run(db, user, *, source="schedule", name="Build watch") -> str:
    builtin_triggers.ensure_builtin_definitions(db, user.id)
    definition = definitions.create_definition(db, user.id, name=name, objective="x")
    record, _ = definitions.enqueue_definition_run(
        db, definition, occurrence_key=f"t:{source}:{name}", kind=models.RuntimeTriggerKind.MANUAL, source=source
    )
    return record.trigger_id


def _waiting_titles(db, user) -> list[str]:
    return [item.title for item in waiting_list.of(db, user).items]


def test_every_kind_has_a_level_and_an_unknown_kind_is_refused(db, user):
    """A sender cannot invent a kind to get past the gate."""
    assert set(gate.LEVELS.values()) == {gate.URGENT, gate.NORMAL}
    with pytest.raises(KeyError):
        gate.verdict(db, user.id, "whatever")


def test_quiet_hours_hold_normal_kinds_and_let_urgent_ones_through(db, user):
    """Quiet hours are 22 to 7 on the owner's clock unless changed."""
    assert gate.verdict(db, user.id, "alert", NOON) == gate.SEND
    assert gate.verdict(db, user.id, "alert", NIGHT) == gate.QUIET
    assert gate.verdict(db, user.id, "push", NIGHT) == gate.QUIET
    for kind in ("conversation", "urgent_alert", "answer", "test"):
        assert gate.verdict(db, user.id, kind, NIGHT) == gate.SEND


def test_the_day_limit_counts_all_channels_and_starts_again_the_next_day(db, user):
    """What was sent on any channel counts; the next day is free again, and ``0`` means no limit."""
    preferences = push_preferences.get(db, user.id)
    preferences.daily_limit = 3
    gate.count(db, user.id, 2, NOON)
    assert gate.verdict(db, user.id, "alert", NOON) == gate.SEND
    gate.count(db, user.id, 1, NOON)
    assert gate.verdict(db, user.id, "alert", NOON) == gate.LIMIT
    assert gate.verdict(db, user.id, "push", NOON) == gate.LIMIT
    assert gate.verdict(db, user.id, "conversation", NOON) == gate.SEND
    assert gate.verdict(db, user.id, "alert", NOON + timedelta(days=1)) == gate.SEND
    preferences.daily_limit = 0
    assert gate.verdict(db, user.id, "alert", NOON) == gate.SEND


def test_a_telegram_alert_at_night_waits_in_janus_and_arrives_gathered_in_the_morning(db, user, telegram, clock):
    """Nothing is lost: the held messages wait in "Waiting for you" and go out in one message after the quiet hours."""
    clock(NIGHT)
    context = SimpleNamespace(db=db, user=user, turn_trace=None)
    (notify,) = telegram_toolbox.build_telegram_notify_tools(context, run_trigger_id=_run(db, user))
    (other,) = telegram_toolbox.build_telegram_notify_tools(
        context, run_trigger_id=_run(db, user, name="Rent check", source="manual")
    )

    assert "quiet time" in notify.invoke({"message": "The build failed twice."})
    assert "quiet time" in other.invoke({"message": "Rent is due on Friday."})

    assert telegram == []
    assert sorted(_waiting_titles(db, user)) == [
        "Build watch: The build failed twice.",
        "Rent check: Rent is due on Friday.",
    ]
    assert telegram_held.release(db) == 0  # still night

    clock(MORNING)
    assert telegram_held.release(db) == 1
    assert telegram == [
        "2 messages waited for you:\n\nBuild watch: The build failed twice.\n\nRent check: Rent is due on Friday."
    ]
    assert telegram_held.release(db) == 0
    assert push_preferences.get(db, user.id).sent_count == 1


def test_an_answer_to_the_owners_own_telegram_message_goes_out_at_night(db, user, telegram, clock):
    """Whoever just wrote is awake."""
    clock(NIGHT)
    context = SimpleNamespace(db=db, user=user, turn_trace=None)
    (answer,) = telegram_toolbox.build_telegram_notify_tools(
        context, run_trigger_id=_run(db, user, source="event:telegram.message_received")
    )
    assert answer.invoke({"message": "Done."}) == "Sent to the owner's Telegram."
    assert telegram == ["Done."]


def test_telegram_messages_past_the_day_limit_wait_for_the_next_day(db, user, telegram, clock):
    """The limit holds back like the night does, and says so to the run."""
    push_preferences.get(db, user.id).daily_limit = 1
    db.commit()
    assert telegram_service.send_to_owner(db, user.id, "one", kind="alert") == gate.SEND
    assert telegram_service.send_to_owner(db, user.id, "two", kind="alert") == gate.LIMIT
    assert "used up" in gate.note(gate.LIMIT)
    assert telegram == ["one"]
    assert telegram_held.release(db) == 0

    clock(NOON + timedelta(days=1))
    assert telegram_held.release(db) == 1
    assert telegram == ["one", "two"]


def test_held_messages_of_a_disconnected_bot_are_not_tried_forever(db, user, telegram, clock):
    """Without a linked chat there is nobody to send to; the conversation stays."""
    clock(NIGHT)
    telegram_service.send_to_owner(db, user.id, "later", kind="alert")
    db.query(models.TelegramBot).delete()
    db.commit()
    clock(MORNING)
    assert telegram_held.release(db) == 0
    assert gate.waiting(db, telegram_service.CHANNEL) == {}
    assert _waiting_titles(db, user) == ["later"]


def test_a_failed_gathered_message_is_tried_again(db, user, telegram, clock, monkeypatch):
    """A Telegram outage does not lose what was held."""
    clock(NIGHT)
    telegram_service.send_to_owner(db, user.id, "later", kind="alert")
    clock(MORNING)

    def down(_bot, _text, _buttons=None):
        raise telegram_service.TelegramError("Telegram is down")

    monkeypatch.setattr(telegram_service, "send_text", down)
    assert telegram_held.release(db) == 0
    assert len(gate.waiting(db, telegram_service.CHANNEL)[user.id]) == 1
    assert push_preferences.get(db, user.id).sent_count == 0


def test_an_urgent_conversation_is_announced_on_telegram_at_night(db, user, telegram, clock):
    """A conversation a run marked urgent is what the night is interrupted for."""
    from janus.services.conversation_service import ConversationService

    clock(NIGHT)
    conversation = ConversationService(db).start_janus_conversation(
        user.id, title="Water in the cellar", message="The sensor reports water.", trigger_id=_run(db, user)
    )
    assert telegram_service.announce_conversation(db, user.id, conversation.id) is True
    assert telegram == ["Water in the cellar\n\nThe sensor reports water."]


def test_a_whatsapp_alert_at_night_waits_in_janus(db, user, clock, monkeypatch):
    """WhatsApp sends nothing later: the conversation is what the owner gets."""
    db.add(
        models.NotificationPreference(
            user_id=user.id, secretary_whatsapp_enabled=True, secretary_whatsapp_number="+4915112345678"
        )
    )
    db.add(models.WhatsAppAccount(user_id=user.id, display_name="Phone", is_enabled=True))
    db.commit()
    sent: list[str] = []
    monkeypatch.setattr(
        whatsapp_worker, "send_text_message", lambda _account, _jid, text: (sent.append(text), NOON)[1:] and ("m", NOON)
    )
    (notify,) = build_whatsapp_notify_tools(ToolContext(db=db, user=user), run_trigger_id=_run(db, user))

    clock(NIGHT)
    result = notify.invoke({"message": "Flight moved"})
    assert result["sent"] is False and "quiet time" in result["held"]
    assert sent == []
    assert _waiting_titles(db, user) == ["Build watch: Flight moved"]
    assert gate.waiting(db, "whatsapp") == {}


def test_web_push_waits_for_the_limit_and_counts_one_per_notification(db, user):
    """Two devices hearing of one due task is one notification on the owner's day."""
    service = PushSubscriptionService(db)
    for name in ("phone", "laptop"):
        endpoint = f"https://fcm.googleapis.com/fcm/send/{name}"
        db.add(models.PushSubscription(user_id=user.id, name=name, endpoint=endpoint, p256dh="k", auth="a"))
    db.commit()
    pushed: list[str] = []

    def sender(endpoint, _p256dh, _auth, message):
        pushed.append(endpoint)
        return web_push.PushResult(ok=True)

    service.notify_new_items(user, sender, now=NOON)  # the baseline: what is there already is not announced
    preferences = push_preferences.get(db, user.id)
    preferences.daily_limit = 1
    db.commit()

    def task(title: str, due_at: datetime) -> None:
        db.add(models.PlannerTask(user_id=user.id, title=title, due_at=due_at))
        db.commit()

    task("Send the tax form", NOON + timedelta(minutes=1))
    assert service.notify_new_items(user, sender, now=NOON + timedelta(minutes=2)) == 2
    assert preferences.sent_count == 1
    task("Call the bank", NOON + timedelta(minutes=3))
    assert service.notify_new_items(user, sender, now=NOON + timedelta(minutes=4)) == 0
    assert len(pushed) == 2
    # The next day it is announced: held, not lost.
    assert service.notify_new_items(user, sender, now=NOON + timedelta(days=1)) >= 2


def test_held_messages_go_with_their_user(db, user, telegram, clock):
    """SQLite may reuse the id."""
    clock(NIGHT)
    telegram_service.send_to_owner(db, user.id, "later", kind="alert")
    user_deletion.delete_user(db, user)
    assert db.query(models.HeldMessage).count() == 0


# --- Every sender goes through the gate ---------------------------------------------------------------------

#: The calls that put something on a channel to the owner, and the only files that may make them. Each of
#: these files asks the gate first, or is named here with the reason it need not.
RAW_SENDS = {
    # The Bot API call itself.
    r'"sendMessage"': {"services/telegram_service.py"},
    # Telegram text: the service (behind the gate), and the chat, which answers the owner who is writing there.
    r"\bsend_text\(bot\b|telegram_service\.send_text\b": {
        "services/telegram_service.py",
        "websocket/telegram_chat.py",
    },
    # A message the gate already let through: the entry point itself and the gathered message.
    r"\bsend_counted\(": {"services/telegram_service.py", "services/telegram_held.py"},
    # Web Push: the subscription service (behind the gate; its test push is the owner's own click).
    r"\bweb_push\.send\b": {"services/push_subscription_service.py"},
    # WhatsApp to the owner's own number: the alert tool (behind the gate) and the retry of the urgent check's
    # alert, which the gate lets through at any hour.
    r"secretary_whatsapp_number": {
        "agent_toolboxes/whatsapp.py",
        "workers/vacation.py",
        "services/secretary_service.py",
        "models/users.py",
        "schemas/email.py",
        "api/emails.py",
    },
}


@pytest.mark.parametrize("pattern", sorted(RAW_SENDS))
def test_only_gated_modules_send_to_the_owner(pattern):
    """A new sender must go through ``notification_gate`` or be added here with its reason."""
    found = {
        str(path.relative_to(SOURCE))
        for path in SOURCE.rglob("*.py")
        if re.search(pattern, path.read_text(encoding="utf-8"))
    }
    assert found <= RAW_SENDS[pattern], f"new sender(s) outside the gate: {sorted(found - RAW_SENDS[pattern])}"


def test_the_gated_senders_ask_the_gate():
    """The channel entry points cannot be called without naming a kind, and each consults the gate."""
    kind = inspect.signature(telegram_service.send_to_owner).parameters["kind"]
    assert kind.kind is inspect.Parameter.KEYWORD_ONLY and kind.default is inspect.Parameter.empty
    for relative in (
        "services/telegram_service.py",
        "services/telegram_held.py",
        "services/push_subscription_service.py",
        "agent_toolboxes/whatsapp.py",
    ):
        assert "notification_gate.verdict(" in (SOURCE / relative).read_text(encoding="utf-8"), relative


def test_several_new_things_at_once_stay_within_what_is_left_of_the_day(db, user):
    """With room for one more, one goes out now; the other is announced the next day."""
    service = PushSubscriptionService(db)
    db.add(
        models.PushSubscription(
            user_id=user.id, name="phone", endpoint="https://fcm.googleapis.com/fcm/send/phone", p256dh="k", auth="a"
        )
    )
    db.commit()
    pushed: list[str] = []

    def sender(_endpoint, _p256dh, _auth, message):
        pushed.append(message["body"])
        return web_push.PushResult(ok=True)

    service.notify_new_items(user, sender, now=NOON)
    preferences = push_preferences.get(db, user.id)
    preferences.daily_limit = 1
    for title in ("Send the tax form", "Call the bank"):
        db.add(models.PlannerTask(user_id=user.id, title=title, due_at=NOON + timedelta(minutes=1)))
    db.commit()
    assert gate.left_today(db, user.id, NOON) == 1

    assert service.notify_new_items(user, sender, now=NOON + timedelta(minutes=2)) == 1
    assert preferences.sent_count == 1 and len(pushed) == 1
    assert gate.left_today(db, user.id, NOON + timedelta(minutes=2)) == 0
    assert service.notify_new_items(user, sender, now=NOON + timedelta(minutes=4)) == 0

    assert service.notify_new_items(user, sender, now=NOON + timedelta(days=1)) >= 1
    assert len(set(pushed)) >= 2
    preferences.daily_limit = 0
    assert gate.left_today(db, user.id, NOON) is None
