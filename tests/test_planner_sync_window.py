"""The planner sync mirrors its window: removed items go, six weeks arrive, and growing the window stays quiet."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from janus import database, models, planner_service
from janus import trigger_definition_service as definitions
from janus.services.local_planner_service import LocalPlannerService
from janus.trigger_events import TriggerEvent


class _FakeConnector:
    """Answers like a provider: only the events overlapping the asked range."""

    def __init__(self):
        self.tasks: list[dict] = []
        self.events: list[dict] = []
        self.error: Exception | None = None

    def fetch_tasks(self):
        return [dict(task) for task in self.tasks]

    def fetch_events(self, start, end):
        if self.error:
            raise self.error
        return [dict(event) for event in self.events if event["end_time"] > start and event["start_time"] < end]


@pytest.fixture
def planner(db, monkeypatch):
    """A Google Calendar account on a fake connector, subscribed to new calendar events."""
    user = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(user)
    db.commit()
    account = models.PlannerAccount(name="Work", provider=models.Provider.GOOGLE_CALENDAR, user_id=user.id, token="x")
    db.add(account)
    db.commit()
    definitions.create_definition(
        db,
        user.id,
        name="New event",
        objective="React.",
        tool_ids=["core"],
        kind="event",
        event_type=TriggerEvent.PLANNER_CALENDAR_EVENT_CREATED.value,
        timezone="UTC",
    )
    fake = _FakeConnector()
    monkeypatch.setattr(planner_service.PlannerService, "get_connector", lambda self, account: fake)

    def sync():
        planner_service.PlannerService(db).sync_all()
        db.expire_all()

    return SimpleNamespace(fake=fake, account=account, user=user, sync=sync)


def _today() -> datetime:
    """Asked anew each time: a long test run can pass midnight."""
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def _event(key: str, days: float, calendar: str = "primary") -> dict:
    start = _today() + timedelta(days=days, hours=9)
    return {
        "external_id": f"{calendar}:{key}",
        "summary": key,
        "start_time": start,
        "end_time": start + timedelta(hours=1),
    }


def _task(key: str) -> dict:
    return {"external_id": key, "title": key, "status": models.TaskStatus.TODO, "due_date": None}


def _events(db) -> set[str]:
    return {event.summary for event in db.query(models.CalendarEvent)}


def _announced(db) -> list[str]:
    return [
        run.payload["event"]["summary"] for run in db.query(models.RuntimeTrigger).order_by(models.RuntimeTrigger.id)
    ]


def test_a_cancelled_event_and_a_task_done_elsewhere_disappear(db, planner):
    """What the provider no longer lists leaves the briefing too."""
    planner.fake.events = [_event("Dentist", 0), _event("Standup", 0)]
    planner.fake.tasks = [_task("Taxes"), _task("Groceries")]
    planner.sync()
    planner.fake.events = planner.fake.events[1:]
    planner.fake.tasks = planner.fake.tasks[1:]
    planner.sync()

    assert _events(db) == {"Standup"}
    assert [task["title"] for task in LocalPlannerService(db).list_tasks(planner.user.id)] == ["Groceries"]
    briefing = planner_service.PlannerService(db).get_todays_summary(user_id=planner.user.id)
    assert "Standup" in briefing and "Dentist" not in briefing and "Taxes" not in briefing


def test_events_outside_the_window_and_of_other_sources_stay(db, planner):
    """Past events were not asked for; reminders and other accounts are not this account's to remove."""
    other = models.PlannerAccount(
        name="Paused", provider=models.Provider.GOOGLE_CALENDAR, user_id=planner.user.id, token="x", is_active=False
    )
    db.add(other)
    db.flush()
    rows = (("Last week", planner.account.id, -7), ("Other account", other.id, 1), ("Reminder", None, 1))
    for summary, account_id, days in rows:
        start = (_today() + timedelta(days=days)).replace(tzinfo=None)
        db.add(
            models.CalendarEvent(
                planner_account_id=account_id,
                external_id=summary,
                summary=summary,
                start_time=start,
                end_time=start + timedelta(hours=1),
            )
        )
    db.commit()
    planner.sync()
    assert _events(db) == {"Last week", "Other account", "Reminder"}


def test_a_failed_fetch_removes_nothing(db, planner):
    """An outage is not an empty calendar, and the tasks fetched before it failed stay as they were."""
    planner.fake.events, planner.fake.tasks = [_event("Dentist", 0)], [_task("Taxes")]
    planner.sync()
    planner.fake.tasks, planner.fake.error = [], RuntimeError("503")
    planner.sync()
    assert _events(db) == {"Dentist"}
    assert db.query(models.TaskRecord).count() == 1
    assert planner.account.last_sync_error == "503"


def test_the_sync_covers_the_six_week_outlook(db, planner):
    """An event in five weeks reaches the preparation outlook; one in three months does not."""
    planner.fake.events = [_event("Conference", 35), _event("Next quarter", 90)]
    planner.sync()
    assert _events(db) == {"Conference"}
    assert "Conference" in planner_service.PlannerService(db).get_todays_summary(user_id=planner.user.id)


def test_an_account_from_before_the_longer_window_is_filled_without_starting_triggers(db, planner):
    """After the update the first sync finds weeks of events that are not news; later ones are."""
    planner.account.last_sync_at = datetime.now(UTC) - timedelta(minutes=30)
    db.commit()
    planner.fake.events = [_event(f"Meeting {day}", day) for day in range(2, 30)]
    planner.sync()
    assert len(_events(db)) == 28 and _announced(db) == []

    planner.fake.events.append(_event("Dentist", 20))
    planner.sync()
    assert _announced(db) == ["Dentist"]


def test_a_newly_selected_calendar_is_a_baseline_too(db, planner):
    """Ticking a second calendar starts no run per event in it, while the first calendar keeps announcing."""
    planner.account.selected_calendar_ids = ["primary"]
    db.commit()
    planner.sync()
    planner.account.selected_calendar_ids = ["primary", "team"]
    db.commit()
    planner.fake.events = [_event("Team lunch", 3, "team"), _event("Dentist", 3)]
    planner.sync()
    assert _events(db) == {"Team lunch", "Dentist"} and _announced(db) == ["Dentist"]

    planner.fake.events.append(_event("Team offsite", 5, "team"))
    planner.sync()
    assert _announced(db) == ["Dentist", "Team offsite"]


def test_unchanged_items_are_not_logged_again(db, planner, monkeypatch, testing_session_local):
    """Weeks of events synced twice an hour must not flood the event log."""
    monkeypatch.setattr(database, "SessionLocal", testing_session_local)
    planner.fake.events, planner.fake.tasks = [_event("Dentist", 1)], [_task("Taxes")]
    planner.sync()

    def item_rows():
        messages = [event.message for event in db.query(models.Event).filter(models.Event.source == "PlannerService")]
        return [message for message in messages if "Dentist" in message or "Taxes" in message]

    before = item_rows()
    planner.sync()
    assert item_rows() == before and len(before) == 2
