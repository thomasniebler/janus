"""A calendar is asked every minute whether it changed, and synced only when it says yes (#239)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from googleapiclient.errors import HttpError

from janus import models, planner_service
from janus.connectors import google, microsoft_calendar
from janus.connectors.microsoft_graph import GraphError, MicrosoftGraphClient
from janus.services import planner_change_checks


class _Calendar:
    """A calendar source that counts what it is asked."""

    def __init__(self):
        self.events: list[dict] = []
        self.changed: bool | None = False
        self.asked_since: list[datetime] = []
        self.fetches = 0

    def fetch_tasks(self):
        return []

    def fetch_events(self, start, end):
        self.fetches += 1
        return [dict(event) for event in self.events]

    def changed_since(self, since):
        self.asked_since.append(since)
        return self.changed


@pytest.fixture(autouse=True)
def nothing_remembered():
    """The marks live in the process: start and end each test without any."""
    planner_change_checks.forget()
    yield
    planner_change_checks.forget()


@pytest.fixture
def planner(db, monkeypatch):
    """A Google Calendar, an Outlook calendar and a Jira source, each on a fake connector."""
    user = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(user)
    db.commit()
    accounts = {}
    for name, provider in (
        ("google", models.Provider.GOOGLE_CALENDAR),
        ("outlook", models.Provider.MICROSOFT_CALENDAR),
        ("jira", models.Provider.JIRA),
    ):
        accounts[name] = models.PlannerAccount(name=name, provider=provider, user_id=user.id, token="x")
        db.add(accounts[name])
    db.commit()
    fakes = {account.id: _Calendar() for account in accounts.values()}
    monkeypatch.setattr(planner_service.PlannerService, "get_connector", lambda self, account: fakes[account.id])
    service = planner_service.PlannerService(db)
    return SimpleNamespace(service=service, **{name: fakes[account.id] for name, account in accounts.items()})


def _event(summary: str) -> dict:
    start = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=2)
    return {
        "external_id": f"primary:{summary}",
        "summary": summary,
        "start_time": start,
        "end_time": start + timedelta(hours=1),
    }


def test_a_calendar_that_changed_is_synced_at_once_and_the_others_are_left_alone(db, planner):
    """Between full syncs only the source that reports a change is read again."""
    planner.service.sync_all()
    before = datetime.now(UTC)
    assert planner.service.sync_changed_calendars() == 0
    assert (planner.google.fetches, planner.outlook.fetches) == (1, 1)

    planner.google.changed = True
    planner.google.events = [_event("Dentist")]
    assert planner.service.sync_changed_calendars() == 1

    assert (planner.google.fetches, planner.outlook.fetches, planner.jira.fetches) == (2, 1, 1)
    assert [event.summary for event in db.query(models.CalendarEvent)] == ["Dentist"]
    # Asked from when the last sync began to read, a little further back for clocks that differ; Jira is not asked.
    assert before - timedelta(seconds=30) < planner.google.asked_since[0] <= before
    assert planner.jira.asked_since == []
    # The sync that followed moved the mark, so the same change is not reported twice.
    assert planner.google.asked_since[-1] < planner.google.asked_since[0] + timedelta(seconds=30)


def test_nothing_is_asked_before_the_first_sync_and_a_source_that_cannot_tell_waits(db, planner):
    """After a restart the full sync comes first; ``None`` leaves the source to its interval."""
    assert planner.service.sync_changed_calendars() == 0
    assert planner.google.asked_since == []

    planner.service.sync_all()
    planner.google.changed = None
    assert planner.service.sync_changed_calendars() == 0
    assert planner.google.fetches == 1


def test_a_failed_sync_keeps_the_mark_so_the_change_is_asked_about_again(db, planner, monkeypatch):
    """The mark moves only when a sync succeeded."""
    planner.service.sync_all()
    planner.google.changed = True
    monkeypatch.setattr(
        planner.google, "fetch_events", lambda start, end: (_ for _ in ()).throw(RuntimeError("offline"))
    )
    planner.service.sync_changed_calendars()
    planner.service.sync_changed_calendars()
    assert planner.google.asked_since[0] == planner.google.asked_since[1]


def test_a_disconnected_microsoft_account_is_skipped(db, planner, monkeypatch):
    """Without a connection there is nothing to ask; the full sync reports it."""
    planner.service.sync_all()

    def connector(self, account):
        raise RuntimeError("Microsoft is not connected. Connect it in Settings.")

    monkeypatch.setattr(planner_service.PlannerService, "get_connector", connector)
    assert planner.service.sync_changed_calendars() == 0


# --- What the connectors ask --------------------------------------------------------------------


class _Events:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def events(self):
        return self

    def list(self, **params):
        self.calls.append(params)
        page = self.pages[params["calendarId"]]
        if isinstance(page, Exception):
            raise page
        return SimpleNamespace(execute=lambda: page)


def _google(monkeypatch, pages, calendars=("primary", "family")):
    service = _Events(pages)
    account = SimpleNamespace(selected_calendar_ids=list(calendars), token="x")
    connector = google.GoogleCalendarConnector(account)
    monkeypatch.setattr(connector, "_get_credentials", lambda: object())
    monkeypatch.setattr(google, "build_service", lambda api, version, creds: service)
    return connector, service


SINCE = datetime(2027, 1, 2, 9, 30, 15, tzinfo=UTC)


def test_google_is_asked_for_one_event_updated_since_then_per_calendar(monkeypatch):
    """One tiny request per calendar; the first that has something answers."""
    connector, service = _google(monkeypatch, {"primary": {}, "family": {"items": [{"id": "e1"}]}})
    assert connector.changed_since(SINCE) is True
    assert service.calls == [
        {"calendarId": calendar, "updatedMin": "2027-01-02T09:30:15Z", "maxResults": 1, "fields": "items(id)"}
        for calendar in ("primary", "family")
    ]

    connector, service = _google(monkeypatch, {"primary": {"items": []}, "family": {}})
    assert connector.changed_since(SINCE) is False


def test_google_cannot_tell_when_the_request_fails(monkeypatch):
    """A refused or failed request is no answer and no error here."""
    refused = HttpError(SimpleNamespace(status=403, reason="Forbidden"), b"{}")
    for failure in (refused, OSError("no route")):
        connector, _service = _google(monkeypatch, {"primary": failure})
        assert connector.changed_since(SINCE) is None
    assert google.GoogleTasksConnector(SimpleNamespace(token="x")).changed_since(SINCE) is None


def test_outlook_is_asked_for_one_event_modified_since_then(monkeypatch):
    """The default calendar when none is selected; a Graph error is no answer."""
    asked = []

    class _Client:
        failure: Exception | None = None

        def list_calendars(self):
            return [{"id": "other", "is_default": False}, {"id": "main", "is_default": True}]

        def calendar_changed_since(self, calendar_id, since):
            asked.append((calendar_id, since))
            if self.failure:
                raise self.failure
            return calendar_id == "main"

        def close(self):
            asked.append("closed")

    client = _Client()
    connector = microsoft_calendar.MicrosoftCalendarConnector(
        SimpleNamespace(selected_calendar_ids=None), lambda: client
    )
    assert connector.changed_since(SINCE) is True
    assert asked == [("main", SINCE), "closed"]

    for failure in (GraphError("throttled"), httpx.ConnectError("offline")):
        client.failure = failure
        assert connector.changed_since(SINCE) is None


def test_the_graph_request_filters_by_the_time_of_the_last_change():
    """One event id at most, of the events changed since then."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["params"] = request.url.raw_path.decode().split("?")[0], dict(request.url.params)
        return httpx.Response(200, json={"value": [{"id": "e1"}]})

    client = MicrosoftGraphClient(lambda: "token", transport=httpx.MockTransport(handler))
    assert client.calendar_changed_since("cal/1", SINCE) is True
    assert seen["path"].endswith("/me/calendars/cal%2F1/events")
    assert seen["params"] == {"$filter": "lastModifiedDateTime ge 2027-01-02T09:30:15Z", "$top": "1", "$select": "id"}
