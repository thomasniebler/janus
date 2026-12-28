"""Changing the owner's Google Calendar: what is sent to Google, what is stored, and what is refused."""

import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from janus import models, planner_service, security
from janus.agent_toolboxes import calendar as calendar_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.capability_profile import user_connected_capabilities
from janus.connectors import google as google_connector
from janus.services import google_client
from janus.services import oauth_connection_service as connections

READ_ONLY = [*google_client.REQUIRED_SCOPES]
MAY_WRITE = [*READ_ONLY, google_client.CALENDAR_WRITE_SCOPE]
MAIN = {"id": "me@example.com", "summary": "Me", "primary": True, "accessRole": "owner"}
FAMILY = {"id": "family@group.calendar.google.com", "summary": "Family", "accessRole": "writer"}
HOLIDAYS = {"id": "holidays@google.com", "summary": "Holidays", "accessRole": "reader"}
CALENDARS = (200, {"items": [HOLIDAYS, FAMILY, MAIN]})
BERLIN = (200, {"timeZone": "Europe/Berlin"})


def _owner(db, scopes, name="cal") -> models.User:
    user = models.User(username=name, hashed_password="x")
    db.add(user)
    db.commit()
    blob = json.dumps(
        {
            "token": "t",
            "refresh_token": "r",
            "client_id": "c",
            "client_secret": "s",
            "expiry": "2099-01-01T00:00:00Z",  # No refresh, so no request to Google's token endpoint.
        }
    )
    connections.upsert_connection(db, user.id, connections.GOOGLE, account_email=None, credentials=blob, scopes=scopes)
    db.add(
        models.PlannerAccount(
            name="Google Calendar",
            provider=models.Provider.GOOGLE_CALENDAR,
            token=security.security_service.encrypt(blob),
            user_id=user.id,
            is_active=True,
        )
    )
    db.commit()
    return user


@pytest.fixture
def owner(db) -> models.User:
    """A user who allowed calendar changes."""
    return _owner(db, MAY_WRITE)


@pytest.fixture
def google(monkeypatch):
    """Answer the next Google requests with the given bodies; returns the recorded requests."""

    def answer(*responses):
        sequence = HttpMockSequence([({"status": str(status)}, json.dumps(body)) for status, body in responses])
        monkeypatch.setattr(
            google_connector, "build_service", lambda api, version, creds: build(api, version, http=sequence)
        )
        return sequence.request_sequence

    return answer


def _tools(db, user):
    return {tool.name: tool for tool in calendar_toolbox.build_calendar_write_tools(ToolContext(db=db, user=user))}


def _event(event_id="new", start="2027-03-05T14:00:00+01:00", end="2027-03-05T15:00:00+01:00", **fields):
    key = "dateTime" if "T" in start else "date"
    return {"id": event_id, "summary": "Dentist", "start": {key: start}, "end": {key: end}, **fields}


def _stored(db, user, external_id="primary:abc", summary="Dentist") -> models.CalendarEvent:
    account = db.query(models.PlannerAccount).filter_by(user_id=user.id).one()
    row = models.CalendarEvent(
        planner_account_id=account.id,
        external_id=external_id,
        summary=summary,
        start_time=datetime(2027, 3, 5, 13),
        end_time=datetime(2027, 3, 5, 14),
    )
    db.add(row)
    db.commit()
    return row


def test_create_writes_local_time_into_the_main_calendar_and_stores_it(db, owner, google):
    """A time without an offset is the calendar's own; the event is visible in Janus at once."""
    requests = google(CALENDARS, BERLIN, (200, _event(htmlLink="https://calendar.google.com/x")))

    result = _tools(db, owner)["create_calendar_event"].invoke({"title": " Dentist ", "start": "2027-03-05T14:00"})

    uri, method, body, _headers = requests[2]
    assert method == "POST" and urlsplit(uri).path.endswith("/calendars/primary/events")
    assert parse_qs(urlsplit(uri).query)["sendUpdates"] == ["none"]
    assert json.loads(body) == {
        "summary": "Dentist",
        "start": {"dateTime": "2027-03-05T14:00:00+01:00", "timeZone": "Europe/Berlin"},
        "end": {"dateTime": "2027-03-05T15:00:00+01:00", "timeZone": "Europe/Berlin"},
    }
    row = db.get(models.CalendarEvent, result["event_id"])
    assert (row.external_id, row.start_time) == ("primary:new", datetime(2027, 3, 5, 13))
    assert (result["calendar"], result["link"]) == ("Me", "https://calendar.google.com/x")


def test_the_next_sync_does_not_report_janus_own_event_as_new(db, owner, google, monkeypatch):
    """The stored copy matches what the sync fetches, so no automation starts on Janus's own change."""
    account = db.query(models.PlannerAccount).filter_by(user_id=owner.id).one()
    account.last_sync_at = datetime.now(UTC)
    account.baselined_calendar_ids = []
    db.commit()
    start, end = "2027-03-05T14:00:00+01:00", "2027-03-05T15:00:00+01:00"
    google(CALENDARS, BERLIN, (200, _event(start=start, end=end)))
    _tools(db, owner)["create_calendar_event"].invoke({"title": "Dentist", "start": "2027-03-05T14:00"})

    published = []
    monkeypatch.setattr(
        planner_service.planner_trigger_events,
        "publish",
        lambda db, account, pending, synced_at: published.extend(pending),
    )
    google((200, {"items": [_event(start=start, end=end)]}))
    planner_service.PlannerService(db).sync_all(owner.id)

    assert published == []
    assert db.query(models.CalendarEvent).count() == 1


def test_an_event_across_the_clock_change_keeps_its_length(db, owner, google):
    """One hour from 02:30 summer time ends at 02:30 winter time, not at 03:30."""
    requests = google(CALENDARS, BERLIN, (200, _event()))
    _tools(db, owner)["create_calendar_event"].invoke({"title": "Night shift", "start": "2027-10-31T02:30"})
    sent = json.loads(requests[2][2])
    assert sent["start"]["dateTime"] == "2027-10-31T02:30:00+02:00"
    assert sent["end"]["dateTime"] == "2027-10-31T02:30:00+01:00"


def test_googles_answer_is_treated_as_untrusted():
    """On a shared calendar the returned event can carry text other people wrote."""
    assert calendar_toolbox.CALENDAR_WRITE_ENTRY.reads_untrusted_content


def test_all_day_events_name_their_last_day(db, owner, google):
    """Google's end is exclusive; the tool's end is the last day."""
    requests = google(CALENDARS, BERLIN, (200, _event(start="2027-03-05", end="2027-03-08")))
    _tools(db, owner)["create_calendar_event"].invoke({"title": "Trip", "start": "2027-03-05", "end": "2027-03-07"})
    sent = json.loads(requests[2][2])
    assert (sent["start"], sent["end"]) == ({"date": "2027-03-05"}, {"date": "2027-03-08"})


def test_another_calendar_is_used_by_name_only_when_it_may_be_changed(db, owner, google):
    """A calendar that is not synced is written to, but not stored: the sync would drop the row."""
    requests = google(CALENDARS, BERLIN, (200, _event()))
    create = _tools(db, owner)["create_calendar_event"]
    result = create.invoke({"title": "Dentist", "start": "2027-03-05T14:00", "calendar": "family"})
    assert "/calendars/family%40group.calendar.google.com/events" in requests[2][0]
    assert (result["event_id"], result["calendar"]) == (None, "Family")
    assert db.query(models.CalendarEvent).count() == 0

    google(CALENDARS)
    with pytest.raises(ValueError, match="it may change: Family, Me"):
        create.invoke({"title": "Dentist", "start": "2027-03-05T14:00", "calendar": "Holidays"})


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"title": " ", "start": "2027-03-05"}, "must not be blank"),
        ({"title": "A", "start": "tomorrow"}, "not a date or time"),
        ({"title": "A", "start": "2027-03-05T14:00", "end": "2027-03-05"}, "both be dates or both be times"),
        ({"title": "A", "start": "2027-03-05T14:00", "end": "2027-03-05T13:00"}, "end must be after"),
    ],
)
def test_unusable_input_never_reaches_the_calendar(db, owner, google, arguments, message):
    """Unusable input is refused before anything is written."""
    requests = google(CALENDARS, BERLIN)
    with pytest.raises(ValueError, match=message):
        _tools(db, owner)["create_calendar_event"].invoke(arguments)
    assert all(method == "GET" for _uri, method, _body, _headers in requests)


def test_moving_an_event_keeps_its_length_and_other_fields(db, owner, google):
    """Only what changes is sent."""
    row = _stored(db, owner)
    current = _event("abc", end="2027-03-05T15:30:00+01:00")
    moved = _event("abc", "2027-03-06T09:00:00+01:00", "2027-03-06T10:30:00+01:00", attendees=[{"email": "a@b.c"}])
    requests = google(BERLIN, (200, current), (200, moved))

    result = _tools(db, owner)["update_calendar_event"].invoke(
        {"event_id": row.id, "current_title": "dentist", "start": "2027-03-06T09:00"}
    )

    uri, method, body, _headers = requests[2]
    sent = json.loads(body)
    assert method == "PATCH" and urlsplit(uri).path.endswith("/calendars/primary/events/abc")
    assert set(sent) == {"start", "end"}
    assert sent["end"]["dateTime"] == "2027-03-06T10:30:00+01:00"
    assert "not notified" in result["note"]
    db.refresh(row)
    assert row.end_time == datetime(2027, 3, 6, 9, 30)


def test_a_timed_event_can_become_an_all_day_one(db, owner, google):
    """The old time is cleared, or Google would refuse the patch."""
    row = _stored(db, owner)
    requests = google(BERLIN, (200, _event("abc")), (200, _event("abc", "2027-03-06", "2027-03-07")))
    _tools(db, owner)["update_calendar_event"].invoke(
        {"event_id": row.id, "current_title": "Dentist", "start": "2027-03-06"}
    )
    sent = json.loads(requests[2][2])
    assert sent["start"] == {"date": "2027-03-06", "dateTime": None, "timeZone": None}
    assert sent["end"]["date"] == "2027-03-07"


def test_a_changed_title_needs_no_time(db, owner, google):
    """A new title alone is one request; no field at all is refused."""
    row = _stored(db, owner)
    requests = google((200, _event("abc")))
    update = _tools(db, owner)["update_calendar_event"]
    update.invoke({"event_id": row.id, "current_title": "Dentist", "title": "Dr. Who", "location": ""})
    assert json.loads(requests[0][2]) == {"summary": "Dr. Who", "location": ""}
    with pytest.raises(ValueError, match="at least one field"):
        update.invoke({"event_id": row.id, "current_title": "Dentist"})


@pytest.mark.parametrize("status", [204, 404, 410])
def test_delete_removes_the_event_even_when_google_has_none(db, owner, google, status):
    """An event already gone in Google leaves only the stored copy to remove."""
    row = _stored(db, owner, "family@group.calendar.google.com:abc_20270305T130000Z")
    requests = google((status, {}))
    result = _tools(db, owner)["delete_calendar_event"].invoke({"event_id": row.id, "current_title": "Dentist"})
    assert result == {"deleted": "Dentist"}
    uri, method, _body, _headers = requests[0]
    assert method == "DELETE" and "/events/abc_20270305T130000Z" in uri
    db.expire_all()
    assert db.query(models.CalendarEvent).count() == 0


def test_only_the_named_event_of_the_owner_is_touched(db, owner, google):
    """The card shows a title, so the id must belong to it; another user's event looks missing."""
    row = _stored(db, owner)
    other = _owner(db, MAY_WRITE, "other")
    requests = google()
    with pytest.raises(ValueError, match="is called 'Dentist'"):
        _tools(db, owner)["delete_calendar_event"].invoke({"event_id": row.id, "current_title": "Lunch"})
    with pytest.raises(ValueError, match="not an event of the connected"):
        _tools(db, other)["delete_calendar_event"].invoke({"event_id": row.id, "current_title": "Dentist"})
    assert requests == []


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (403, {"error": {"errors": [{"reason": "insufficientPermissions"}]}}, "Allow calendar changes"),
        (403, {"error": {"errors": [{"reason": "forbiddenForNonOrganizer"}]}}, "does not let this account"),
        (403, {"error": {"errors": [{"reason": "accessNotConfigured"}]}}, "is not enabled"),
        (403, {"error": {"errors": [{"reason": "rateLimitExceeded"}]}}, "busy right now"),
        (503, {"error": {}}, "busy right now"),
        (400, {"error": {}}, r"refused the request \(400\)"),
    ],
)
def test_refusals_are_explained_and_keep_the_stored_event(db, owner, google, status, body, message):
    """A failed deletion leaves the stored event alone."""
    row = _stored(db, owner)
    google((status, body))
    with pytest.raises(ValueError, match=message):
        _tools(db, owner)["delete_calendar_event"].invoke({"event_id": row.id, "current_title": "Dentist"})
    assert db.query(models.CalendarEvent).count() == 1


@pytest.mark.parametrize(
    ("error", "message"), [(RefreshError("x"), "Reconnect Google"), (ConnectionResetError(), "could not be reached")]
)
def test_an_unusable_connection_is_explained(db, owner, monkeypatch, error, message):
    """An expired sign-in and a lost connection have their own messages."""

    def fail(*_args):
        raise error

    monkeypatch.setattr(google_connector, "build_service", fail)
    with pytest.raises(ValueError, match=message):
        _tools(db, owner)["create_calendar_event"].invoke({"title": "A", "start": "2027-03-05"})


def test_without_the_permission_janus_says_how_to_allow_it(db, owner):
    """Regression: with a read-only connection Janus could only say that it had no tool for this."""
    reader = _owner(db, READ_ONLY, "reader")
    assert "calendar.write" in user_connected_capabilities(db, owner)
    assert {"calendar", "calendar.write"} & user_connected_capabilities(db, reader) == {"calendar"}

    def read_tools(user):
        return {tool.name: tool for tool in calendar_toolbox.build_calendar_tools(ToolContext(db=db, user=user))}

    assert "calendar_change_permission" not in read_tools(owner)
    assert "Allow calendar changes" in read_tools(reader)["calendar_change_permission"].invoke({})
    with pytest.raises(ValueError, match="Allow calendar changes"):
        _tools(db, reader)["create_calendar_event"].invoke({"title": "A", "start": "2027-03-05"})
