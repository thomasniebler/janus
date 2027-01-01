"""What Web Push announces besides the inbox, its reminders, the quiet hours and the preferences."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from janus import models, security
from janus.services import push_preferences, user_deletion, web_push
from janus.services.push_subscription_service import MAX_FAILED_CHECKS, REMIND_AFTER, PushSubscriptionService

PASSWORD = "push-pass-1234"
ENDPOINT = "https://web.push.apple.com/QOabc123"
#: Noon UTC, outside the default quiet hours.
NOON = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0, tzinfo=None)
MINUTE = timedelta(minutes=1)


class Phone:
    """A subscribed device of one user: runs checks at chosen times and keeps what it was shown."""

    def __init__(self, db, user) -> None:
        """Subscribe and take the baseline at noon."""
        self.db, self.user = db, user
        self.record = models.PushSubscription(user_id=user.id, name="iPhone", endpoint=ENDPOINT, p256dh="k", auth="a")
        db.add(self.record)
        db.commit()
        self.result = web_push.PushResult(ok=True)
        self.shown: list[dict] = []
        assert self.check(NOON) == []

    def check(self, now: datetime) -> list[tuple[str, str]]:
        """Run one check; return the new notifications as (title, body)."""
        self.shown = []
        PushSubscriptionService(self.db).notify_new_items(self.user, self._send, now=now)
        return [(message["title"], message["body"]) for message in self.shown]

    def _send(self, _endpoint, _p256dh, _auth, message) -> web_push.PushResult:
        self.shown.append(message)
        return self.result


@pytest.fixture
def user(db) -> models.User:
    """The owner."""
    row = models.User(username="owner", hashed_password=security.security_service.get_password_hash(PASSWORD))
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def phone(db, user) -> Phone:
    """The owner's subscribed device."""
    return Phone(db, user)


def _task(db, user, due_at, title="Send the tax form") -> models.PlannerTask:
    task = models.PlannerTask(user_id=user.id, title=title, due_at=due_at)
    db.add(task)
    db.commit()
    return task


def _chat(db, user, *, at=NOON, title="Trip to Rome", last=models.MessageRole.ASSISTANT, **values):
    chat = models.Conversation(user_id=user.id, title=title, **{"unread": True, **values})
    chat.messages.append(models.ConversationMessage(role=models.MessageRole.USER, content="Go", created_at=at))
    if last == models.MessageRole.ASSISTANT:
        chat.messages.append(models.ConversationMessage(role=last, content="Done", created_at=at))
    db.add(chat)
    db.commit()
    return chat


def _ask(db, user, chat, *, at=NOON, title="Which train?"):
    """Put a question with buttons under the newest message of ``chat``, which becomes a thread."""
    main = models.Conversation(user_id=user.id, is_main=True)
    db.add(main)
    db.flush()
    chat.parent_id = main.id
    block = models.ConversationUIBlock(
        block_id=f"q{chat.id}",
        position=0,
        block_type="replies",
        schema_version=1,
        payload={"title": title, "options": ["Early", "Skip"]},
        created_at=at,
    )
    chat.messages[-1].ui_blocks.append(block)
    db.commit()
    return block


def _mail(db, user, **values) -> models.EmailRecord:
    account = db.query(models.EmailAccount).filter_by(user_id=user.id).first()
    if account is None:
        account = models.EmailAccount(user_id=user.id, name=f"m{user.id}", email=f"m{user.id}@example.com")
        db.add(account)
        db.flush()
    defaults = {"sender": "anna@example.com", "subject": "Offer", "received_at": NOON}
    mail = models.EmailRecord(
        account_id=account.id, **{**defaults, "priority": models.Priority.IMPORTANT, "is_read": False, **values}
    )
    db.add(mail)
    db.commit()
    return mail


# -- occasions --------------------------------------------------------------------------------------


def test_an_unwatched_reply_in_the_users_chat_is_announced_once_per_reply(db, user, phone):
    """A later reply in the same chat is news again; a chat the user has open stays silent."""
    chat = _chat(db, user)
    _chat(db, user, title="Open on the screen", unread=False)
    assert phone.check(NOON + MINUTE) == [("Janus answered", "Trip to Rome")]
    assert phone.shown[0]["url"] == f"/chat?conversation={chat.id}"
    assert phone.check(NOON + timedelta(hours=5)) == []  # a reply is no reason to nag

    chat.messages.append(models.ConversationMessage(role=models.MessageRole.ASSISTANT, content="More", created_at=NOON))
    db.commit()
    assert phone.check(NOON + timedelta(hours=5)) == [("Janus answered", "Trip to Rome")]


def test_the_result_of_a_thread_janus_closed_is_announced(db, user, phone):
    """Janus closes a finished thread with its last reply, which the user has not seen yet."""
    _chat(db, user, done_at=NOON, done_by_janus=True)
    assert phone.check(NOON + MINUTE) == [("Janus answered", "Trip to Rome")]


def test_a_failed_reply_says_so(db, user, phone):
    """A failed turn marks the chat unread with the user's message as the last one."""
    _chat(db, user, last=models.MessageRole.USER)
    assert phone.check(NOON + MINUTE) == [("Janus could not answer", "Trip to Rome")]


def test_a_reply_in_a_chat_janus_started_is_one_notification_also_when_it_gets_old(db, user, phone):
    """The user answered there, so it is a reply, and never in addition an inbox item."""
    _chat(db, user, origin="janus", created_at=NOON)
    assert phone.check(NOON + MINUTE) == [("Janus answered", "Trip to Rome")]
    assert phone.check(NOON + timedelta(days=2)) == []


def test_an_open_question_replaces_the_reply_and_is_repeated_until_it_is_answered(db, user, phone):
    """One notification for the reply with the question; then reminders with growing pauses."""
    block = _ask(db, user, _chat(db, user))
    now = NOON + MINUTE
    assert phone.check(now) == [("Janus has a question", "Which train?")]
    assert phone.check(now + timedelta(minutes=59)) == []
    now += REMIND_AFTER[0]
    assert phone.check(now) == [("Reminder: Janus has a question", "Which train?")]
    assert phone.check(now + timedelta(hours=1)) == []
    now += REMIND_AFTER[1]
    assert len(phone.check(now)) == 1

    block.answered_at = now
    db.query(models.Conversation).update({"unread": False})
    db.commit()
    assert phone.check(now + timedelta(days=1)) == []
    assert json.loads(phone.record.reminders) == {}


def test_a_question_on_the_open_screen_is_announced_only_when_it_is_left_alone(db, user, phone):
    """Somebody looking at the question needs no notification."""
    _ask(db, user, _chat(db, user, unread=False))
    assert phone.check(NOON + MINUTE) == []
    assert phone.check(NOON + timedelta(minutes=11)) == [("Janus has a question", "Which train?")]


def test_a_due_task_is_announced_when_its_time_comes_and_again_after_a_new_date(db, user, phone):
    """Not before, not when done, and not for a task that was overdue for long."""
    task = _task(db, user, NOON + timedelta(hours=1))
    _task(db, user, NOON - timedelta(days=3), "Long overdue")
    assert phone.check(NOON + MINUTE) == []
    assert phone.check(NOON + timedelta(hours=1)) == [("Task due", "Send the tax form")]

    task.due_at = NOON + timedelta(hours=3)
    db.commit()
    assert phone.check(NOON + timedelta(hours=2)) == []
    assert phone.check(NOON + timedelta(hours=3)) == [("Task due", "Send the tax form")]
    task.status = models.TaskStatus.DONE
    db.commit()
    assert phone.check(NOON + timedelta(hours=5)) == []


def test_important_mail_is_announced_once_and_keeps_to_the_senders_filter(db, user, phone):
    """Old, read, unimportant, blocked and other people's mail stays silent; mail does not count on the badge."""
    other = models.User(username="other", hashed_password="x")
    db.add_all([other, models.NotificationPreference(user_id=user.id, sender_blocklist="shop@")])
    db.commit()
    mail = _mail(db, user)
    _mail(db, user, received_at=NOON - timedelta(days=2))
    _mail(db, user, is_read=True)
    _mail(db, user, priority=models.Priority.DIGEST)
    _mail(db, user, sender="shop@example.com")
    _mail(db, other)
    assert phone.check(NOON + MINUTE) == [("Mail from anna@example.com", "Offer")]
    assert (phone.shown[0]["url"], phone.shown[0]["badge"]) == (f"/emails?email={mail.id}", 0)
    assert phone.check(NOON + timedelta(hours=5)) == []


# -- reminders --------------------------------------------------------------------------------------


def test_reminders_end_and_can_be_switched_off(db, user, phone):
    """Janus gives up after the last reminder; without reminders everything is said once."""
    _task(db, user, NOON + MINUTE)
    now = NOON + MINUTE
    assert len(phone.check(now)) == 1
    push_preferences.get(db, user.id).remind = False
    db.commit()
    assert phone.check(now + REMIND_AFTER[0]) == []
    push_preferences.get(db, user.id).remind = True
    db.commit()
    for pause in REMIND_AFTER:
        now += pause
        # Later than noon plus the pauses could be night.
        assert phone.check(now) == [("Reminder: Task due", "Send the tax form")]
    assert phone.check(now + timedelta(days=1)) == []


def test_many_reminders_become_one(db, user, phone):
    """A pile of due tasks nags once, not once per task."""
    for index in range(4):
        _task(db, user, NOON + MINUTE, f"Task {index}")
    assert phone.check(NOON + MINUTE) == [("Janus", "4 new items are waiting for you.")]
    assert phone.check(NOON + timedelta(minutes=61)) == [("Janus", "4 things still wait for you.")]
    assert phone.shown[0]["url"] == "/day"


def test_a_reminder_that_cannot_be_delivered_is_retried_then_skipped(db, user, phone):
    """A broken device does not get a request a minute for ever."""
    _task(db, user, NOON + MINUTE)
    phone.check(NOON + MINUTE)
    phone.result = web_push.PushResult(ok=False, error="HTTP 500")
    later = NOON + timedelta(hours=2)
    assert [len(phone.check(later)) for _attempt in range(MAX_FAILED_CHECKS + 1)] == [1] * MAX_FAILED_CHECKS + [0]


# -- baselines, vacation and quiet hours ------------------------------------------------------------


def test_a_device_from_before_the_update_is_not_flooded(db, user, phone):
    """Its baseline covers the inbox only; what already waited elsewhere counts as known."""
    phone.record.watched_occasions = '["inbox"]'
    db.commit()
    _task(db, user, NOON, "Was already due")
    _mail(db, user)
    assert phone.check(NOON + MINUTE) == []
    _task(db, user, NOON + MINUTE, "New")
    assert phone.check(NOON + MINUTE) == [("Task due", "New")]


def test_an_occasion_can_be_switched_off_and_starts_afresh_when_it_is_switched_on(db, user, phone):
    """What came while it was off is not announced afterwards."""
    push_preferences.get(db, user.id).tasks = False
    db.commit()
    _task(db, user, NOON + MINUTE, "While off")
    assert phone.check(NOON + MINUTE) == []
    push_preferences.get(db, user.id).tasks = True
    db.commit()
    assert phone.check(NOON + 2 * MINUTE) == []
    _task(db, user, NOON + 3 * MINUTE, "While on")
    assert phone.check(NOON + 3 * MINUTE) == [("Task due", "While on")]


def test_nothing_is_sent_at_night_and_the_morning_catches_up(db, user, phone):
    """News and reminders wait for the end of the quiet hours."""
    _task(db, user, NOON + MINUTE)
    phone.check(NOON + MINUTE)
    night, morning = NOON + timedelta(hours=10), NOON + timedelta(hours=19)  # 22:00 and 07:00
    _task(db, user, night, "Came at night")
    assert phone.check(night) == []
    assert phone.check(morning - MINUTE) == []
    assert phone.check(morning) == [("Task due", "Came at night"), ("Reminder: Task due", "Send the tax form")]


@pytest.mark.parametrize(
    ("start", "end", "zone", "quiet"),
    [(22, 7, "UTC", False), (11, 13, "UTC", True), (12, 12, "UTC", False), (22, 7, "Asia/Tokyo", False)]
    + [(20, 7, "Asia/Tokyo", True)],
)
def test_quiet_hours_run_on_the_users_clock(db, user, monkeypatch, start, end, zone, quiet):
    """Noon UTC is 21:00 in Tokyo; equal hours mean no quiet time."""
    monkeypatch.setattr(push_preferences, "owner_timezone", lambda *_args: zone)
    row = push_preferences.get(db, user.id)
    row.quiet_start_hour, row.quiet_end_hour = start, end
    assert push_preferences.is_quiet(db, row, NOON) is quiet


def test_a_vacation_ends_open_reminders(db, user, phone, monkeypatch):
    """The digest covers them, so nothing nags after the return."""
    from janus.services import vacation_service

    _task(db, user, NOON + MINUTE)
    phone.check(NOON + MINUTE)
    with monkeypatch.context() as away:
        away.setattr(vacation_service, "is_away", lambda *_args: True)
        assert phone.check(NOON + timedelta(hours=2)) == []
    assert phone.check(NOON + timedelta(hours=3)) == []


# -- preferences over the API -----------------------------------------------------------------------


def test_preferences_are_read_changed_and_checked(client, db, user):
    """Everything is on by default; an hour outside the day is refused; a session is needed."""
    assert client.get("/api/push/preferences").status_code == 401
    login = client.post("/api/auth/login", json={"username": "owner", "password": PASSWORD})
    client.headers[security.CSRF_HEADER_NAME] = login.json()["csrf_token"]
    stored = client.get("/api/push/preferences", params={"timezone": "Europe/Berlin"}).json()
    clock = stored.pop("timezone")
    assert clock
    switches = dict.fromkeys(("replies", "questions", "tasks", "mail", "remind"), True)
    assert stored == {**switches, "quiet_start_hour": 22, "quiet_end_hour": 7, "daily_limit": 30}

    changed = {**stored, "mail": False, "quiet_end_hour": 9, "daily_limit": 0}
    assert client.put("/api/push/preferences", json=changed).json() == {**changed, "timezone": clock}
    assert client.get("/api/push/preferences").json() == {**changed, "timezone": clock}
    assert client.put("/api/push/preferences", json={**changed, "quiet_end_hour": 24}).status_code == 422
    assert client.put("/api/push/preferences", json={**changed, "daily_limit": -1}).status_code == 422


def test_deleting_a_user_deletes_their_preferences(db, user):
    """SQLite may reuse the id."""
    push_preferences.get(db, user.id)
    db.commit()
    user_deletion.delete_user(db, user)
    assert db.query(models.PushPreferences).count() == 0
