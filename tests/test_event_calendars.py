"""Which calendar an event comes from, and into which one a new event goes (services/event_calendars.py)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from janus import database, models, planner_service, security
from janus.agent_toolboxes import calendar as calendar_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.connectors import google as google_connector
from janus.services import event_calendars, google_client, planner_account_service, tool_approval
from janus.services import oauth_connection_service as connections
from janus.tool_registry import ToolRegistryEntry

WORK = {"id": "me@example.com", "name": "Work", "color": "#0088ff", "primary": True, "writable": True}
FAMILY = {"id": "family@group", "name": "Family", "color": "#ff8800", "primary": False, "writable": True}
HOLIDAYS = {"id": "holidays@google", "name": "Holidays", "color": None, "primary": False, "writable": False}
SOON = (datetime.now(UTC) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)


@pytest.fixture
def auth_client(client, db):
    """A client signed in as an ordinary user."""
    user = models.User(username="me", hashed_password=security.security_service.get_password_hash("me"))
    db.add(user)
    db.commit()
    response = client.post("/api/auth/login", json={"username": "me", "password": "me"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client, user


def _account(db, user, *, scopes=(google_client.CALENDAR_WRITE_SCOPE,), selected=None, calendars=(WORK, FAMILY)):
    """A connected Google Calendar whose calendar names were read."""
    blob = json.dumps(
        {
            "token": "t",
            "refresh_token": "r",
            "client_id": "c",
            "client_secret": "s",
            "expiry": "2099-01-01T00:00:00Z",
        }
    )
    connections.upsert_connection(
        db, user.id, connections.GOOGLE, account_email=None, credentials=blob, scopes=list(scopes)
    )
    account = models.PlannerAccount(
        name="Google Calendar",
        provider=models.Provider.GOOGLE_CALENDAR,
        token=security.security_service.encrypt(blob),
        user_id=user.id,
        is_active=True,
        selected_calendar_ids=selected,
        calendars=list(calendars) if calendars is not None else None,
    )
    db.add(account)
    db.commit()
    return account


def _event(db, account, external_id, title="Dentist"):
    row = models.CalendarEvent(
        planner_account_id=account.id,
        external_id=external_id,
        summary=title,
        start_time=SOON.replace(tzinfo=None),
        end_time=(SOON + timedelta(hours=1)).replace(tzinfo=None),
    )
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def google(monkeypatch):
    """Answer the next Google requests with the given bodies; returns the recorded requests."""

    def answer(*bodies):
        sequence = HttpMockSequence([({"status": "200"}, json.dumps(body)) for body in bodies])
        monkeypatch.setattr(
            google_connector, "build_service", lambda api, version, creds: build(api, version, http=sequence)
        )
        return sequence.request_sequence

    return answer


def _google_event(event_id="new"):
    end = SOON + timedelta(hours=1)
    return {
        "id": event_id,
        "summary": "Dentist",
        "start": {"dateTime": SOON.isoformat()},
        "end": {"dateTime": end.isoformat()},
    }


def _listed(client):
    window = {"start": (SOON - timedelta(days=2)).isoformat(), "end": (SOON + timedelta(days=2)).isoformat()}
    return client.get("/api/planner/events", params=window).json()


def test_events_name_their_calendar_and_its_colour(auth_client, db):
    """The main calendar is known by its alias too; an event of Janus itself says so."""
    client, user = auth_client
    account = _account(db, user)
    _event(db, account, "primary:1", "Meeting")
    _event(db, account, "family@group:2", "Zoo")
    client.post(
        "/api/planner/local/events",
        json={"title": "Own", "start_time": SOON.isoformat(), "end_time": SOON.isoformat()},
    )

    shown = {event["title"]: (event["calendar_name"], event["calendar_color"]) for event in _listed(client)}

    assert shown == {"Meeting": ("Work", "#0088ff"), "Zoo": ("Family", "#ff8800"), "Own": ("Janus", None)}


def test_before_the_names_were_read_an_event_names_its_source_only(auth_client, db):
    """An installation that was just updated has no names until its next sync."""
    client, user = auth_client
    _event(db, _account(db, user, calendars=None), "primary:1")
    (event,) = _listed(client)
    assert (event["calendar_name"], event["source_label"]) == (None, "Google Calendar")


def test_the_sync_reads_the_names(db, google):
    """A sync keeps names, colours and access, and drops a colour that is not one."""
    user = models.User(username="sync", hashed_password="x")
    db.add(user)
    db.commit()
    account = _account(db, user, calendars=None)
    google(
        {"items": [_google_event()]},
        {
            "items": [
                {"id": "me@example.com", "summary": "me@example.com", "summaryOverride": "Work", "primary": True}
                | {"accessRole": "owner", "backgroundColor": "#0088ff"},
                {"id": "holidays@google", "summary": "Holidays", "accessRole": "reader"}
                | {"backgroundColor": "url(https://example.com)"},
            ]
        },
    )

    planner_service.PlannerService(db).sync_all(user.id)

    db.refresh(account)
    assert account.last_sync_error is None
    assert account.calendars == [WORK, HOLIDAYS]


def test_a_failed_name_lookup_does_not_fail_the_sync(db, google):
    """The events were read, so the sync counts; the names known so far stay."""
    user = models.User(username="sync", hashed_password="x")
    db.add(user)
    db.commit()
    account = _account(db, user)
    google({"items": [_google_event()]})  # No answer left for the list of calendars.

    planner_service.PlannerService(db).sync_all(user.id)

    db.refresh(account)
    assert (account.last_sync_error, account.calendars) == (None, [WORK, FAMILY])
    assert db.query(models.CalendarEvent).count() == 1


def test_only_synced_writable_calendars_can_take_events(auth_client, db):
    """An event in a calendar Janus does not sync would vanish from its plan, so it is not offered."""
    client, user = auth_client
    account = _account(db, user, calendars=(WORK, FAMILY, HOLIDAYS))
    names = [calendar["name"] for calendar in client.get("/api/planner/event-calendars").json()["calendars"]]
    assert names == ["Work"]

    account.selected_calendar_ids = ["family@group", "holidays@google"]
    db.commit()
    names = [calendar["name"] for calendar in client.get("/api/planner/event-calendars").json()["calendars"]]
    assert names == ["Family"]


def test_without_permission_or_connection_there_is_no_choice(auth_client, db):
    """Then new events stay in Janus, and nothing of Google is offered."""
    client, user = auth_client
    nothing = {"default_id": None, "calendars": []}
    assert client.get("/api/planner/event-calendars").json() == nothing
    _account(db, user, scopes=())
    assert client.get("/api/planner/event-calendars").json() == nothing


def test_the_chosen_calendar_is_kept_until_it_is_no_longer_synced(auth_client, db):
    """The choice can be taken back, and one that cannot take events any more counts as none."""
    client, user = auth_client
    account = _account(db, user, selected=["me@example.com", "family@group"])
    url = "/api/planner/event-calendars"

    assert client.put(url, json={"calendar_id": "family@group"}).json()["default_id"] == "family@group"
    account.selected_calendar_ids = ["me@example.com"]
    db.commit()
    assert client.get(url).json()["default_id"] is None
    assert client.put(url, json={"calendar_id": "family@group"}).status_code == 422
    assert client.put(url, json={"calendar_id": None}).json()["default_id"] is None


def test_a_new_event_goes_into_the_named_google_calendar(auth_client, db, google):
    """It is written to Google, stored, and shown with its calendar at once."""
    client, user = auth_client
    _account(db, user, selected=["me@example.com", "family@group"])
    calendars = {
        "items": [
            {"id": "me@example.com", "summary": "Work", "primary": True, "accessRole": "owner"},
            {"id": "family@group", "summary": "Family", "accessRole": "writer"},
        ]
    }
    requests = google(calendars, {"timeZone": "Europe/Berlin"}, _google_event())

    response = client.post(
        "/api/planner/local/events",
        # No length: the event takes Google's usual hour.
        json={
            "title": "Dentist",
            "start_time": SOON.isoformat(),
            "end_time": SOON.isoformat(),
            "calendar_id": "family@group",
        },
    )

    assert response.status_code == 200
    assert "/calendars/family%40group/events" in requests[2][0]
    sent = json.loads(requests[2][2])
    assert datetime.fromisoformat(sent["start"]["dateTime"]) == SOON
    assert datetime.fromisoformat(sent["end"]["dateTime"]) == SOON + timedelta(hours=1)
    assert response.json()["calendar_name"] == "Family"
    assert [event["title"] for event in _listed(client)] == ["Dentist"]
    assert db.query(models.PlannerEvent).count() == 0


def test_a_refused_event_is_reported_and_not_kept(auth_client, db, monkeypatch):
    """Neither an unknown calendar nor a refusal by Google leaves an event behind."""
    client, user = auth_client
    _account(db, user)
    body = {"title": "Dentist", "start_time": SOON.isoformat(), "end_time": SOON.isoformat()}
    assert client.post("/api/planner/local/events", json={**body, "calendar_id": "x"}).status_code == 422

    def refuse(*_args, **_kwargs):
        raise event_calendars.google_calendar_service.GoogleCalendarWriteError("Google is busy right now.")

    monkeypatch.setattr(event_calendars.GoogleCalendarWriter, "create", refuse)
    response = client.post("/api/planner/local/events", json={**body, "calendar_id": "me@example.com"})
    assert (response.status_code, response.json()["detail"]) == (502, "Google is busy right now.")
    assert _listed(client) == []


def test_a_foreign_calendar_is_out_of_reach(auth_client, db):
    """Another user's connected calendar is neither offered nor written to."""
    client, _user = auth_client
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    _account(db, other)
    assert client.get("/api/planner/event-calendars").json()["calendars"] == []
    assert client.put("/api/planner/event-calendars", json={"calendar_id": "me@example.com"}).status_code == 422


def test_chat_names_the_calendar_and_uses_the_chosen_one(db, google):
    """The tools say where an event is; a new one goes where the user wants new events."""
    user = models.User(username="chat", hashed_password="x")
    db.add(user)
    db.commit()
    account = _account(db, user, selected=["me@example.com", "family@group"])
    row = _event(db, account, "family@group:2")
    context = ToolContext(db=db, user=user)
    tools = {tool.name: tool for tool in calendar_toolbox.build_calendar_tools(context)}
    (listed,) = tools["list_calendar_events"].invoke({"date": SOON.date().isoformat()})
    assert listed["calendar"] == "Family"
    assert tools["get_event_detail"].invoke({"event_id": row.id})["calendar"] == "Family"

    event_calendars.choose_default(db, user.id, "family@group")
    calendars = {
        "items": [
            {"id": "me@example.com", "summary": "Work", "primary": True, "accessRole": "owner"},
            {"id": "family@group", "summary": "Family", "accessRole": "writer"},
        ]
    }
    google(calendars, {"timeZone": "Europe/Berlin"}, _google_event())
    write = {tool.name: tool for tool in calendar_toolbox.build_calendar_write_tools(context)}
    result = write["create_calendar_event"].invoke({"title": "Dentist", "start": "2027-03-05T14:00"})
    assert result["calendar"] == "Family"


def test_the_approval_card_says_which_calendar_changes(db, monkeypatch, testing_session_local):
    """Only what the arguments leave open is added."""
    monkeypatch.setattr(database, "SessionLocal", testing_session_local)
    user = models.User(username="card", hashed_password="x")
    db.add(user)
    db.commit()
    account = _account(db, user, selected=["me@example.com", "family@group"])
    row = _event(db, account, "family@group:2")
    note = calendar_toolbox.CALENDAR_WRITE_ENTRY.approval_note
    assert note is not None

    assert note(user.id, "create_calendar_event", {"title": "A"}) == "The event goes into the calendar “Work”."
    event_calendars.choose_default(db, user.id, "family@group")
    assert note(user.id, "create_calendar_event", {"title": "A"}) == "The event goes into the calendar “Family”."
    assert note(user.id, "create_calendar_event", {"title": "A", "calendar": "Work"}) is None
    assert note(user.id, "delete_calendar_event", {"event_id": row.id}) == "The event is in the calendar “Family”."
    assert note(user.id, "delete_calendar_event", {"event_id": 999}) is None
    assert note(user.id + 1, "delete_calendar_event", {"event_id": row.id}) is None


def test_outlook_calendars_are_named_but_take_no_events(db):
    """Janus only reads Outlook."""
    user = models.User(username="ms", hashed_password="x")
    db.add(user)
    db.commit()
    planner_account_service.upsert_microsoft_calendar_account_for_user(db, user.id)
    db.commit()
    account = planner_account_service.get_microsoft_calendar_account_for_user(db, user.id)
    assert account is not None
    event_calendars.remember(
        account, [{"id": "c1", "name": "Calendar", "is_default": True, "can_edit": True, "color": "#123456"}]
    )
    db.commit()
    named = event_calendars.of_event(account, "c1:e1")
    assert named == {"calendar_name": "Calendar", "calendar_color": "#123456"}
    assert event_calendars.choices(db, user.id) == []


def test_a_failing_note_still_shows_the_card(monkeypatch):
    """The card is what protects the user; the note is an extra."""

    def fail(*_args):
        raise RuntimeError("no database")

    entry = ToolRegistryEntry(
        id="x",
        display_name="X",
        description="Does X.",
        required_capabilities=(),
        operation="write",
        risk_level="low",
        confirmation="required",
        docs_ref=None,
        builder=lambda context: [],
        approval_note=fail,
    )
    broker = object.__new__(tool_approval.ToolApprovalBroker)
    broker._user_id = 1
    assert broker._reason(entry, "x", {}) == "Does X."
