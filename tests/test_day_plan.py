"""Plan my day offers time blocks for what is due, and a promise in a sent mail becomes a suggested task (#240)."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from test_mail_conversations import _item, account, user  # noqa: F401 - fixtures

from janus import models
from janus.connectors import google
from janus.mail import sent
from janus.planner_service import PlannerService
from janus.services import day_plan
from janus.services.local_planner_service import LocalPlannerService
from janus.time_utils import utcnow

BERLIN = ZoneInfo("Europe/Berlin")
#: A Wednesday, 08:20 in Berlin.
NOW = datetime(2027, 1, 6, 7, 20, tzinfo=UTC)


def _at(hour: int, minute: int = 0, day: int = 6) -> datetime:
    """A Berlin wall-clock time as the naive UTC the planner stores."""
    return datetime(2027, 1, day, hour, minute, tzinfo=BERLIN).astimezone(UTC).replace(tzinfo=None)


def _task(db, owner, title: str, **fields) -> dict:
    return LocalPlannerService(db).create_task(owner.id, {"title": title, **fields})


def _event(db, owner, title: str, start: datetime, end: datetime, **fields) -> dict:
    return LocalPlannerService(db).create_event(
        owner.id, {"title": title, "start_time": start, "end_time": end, **fields}
    )


def _blocks(plan: day_plan.DayPlan) -> list[tuple[str, str]]:
    def local(value: datetime) -> str:
        return value.replace(tzinfo=UTC).astimezone(BERLIN).strftime("%H:%M")

    return [(block["title"], f"{local(block['start_time'])}-{local(block['end_time'])}") for block in plan.blocks]


def test_each_due_task_gets_the_next_free_stretch_of_the_working_day(db, user):  # noqa: F811
    """Overdue first, then by priority; blocks keep a pause to events and each other; the plan itself is untouched."""
    _task(db, user, "Tax papers", due_at=_at(17))
    _task(db, user, "Call the landlord", due_at=_at(12, day=4), priority="low")
    _task(db, user, "Slides", scheduled_for=_at(8), priority="high")
    _task(db, user, "Next week's thing", due_at=_at(12, day=13))
    _task(db, user, "No date")
    _event(db, user, "Stand-up", _at(9, 30), _at(10))
    _event(db, user, "Trade fair", _at(0), _at(23, 59), all_day=True)

    plan = day_plan.propose(db, user.id, BERLIN, now=NOW)

    assert _blocks(plan) == [
        ("Time for: Call the landlord", "10:15-11:00"),
        ("Time for: Slides", "11:15-12:00"),
        ("Time for: Tax papers", "12:15-13:00"),
    ]
    assert (plan.due, plan.without_room) == (3, 0)
    assert {block["status"] for block in plan.blocks} == {"pending"}
    assert {block["reason"] for block in plan.blocks} == {day_plan.REASON}
    assert [event["title"] for event in LocalPlannerService(db).list_events(user.id, start=_at(0), end=_at(23))] == [
        "Trade fair",
        "Stand-up",
    ]


def test_a_meeting_that_began_before_the_working_day_still_keeps_its_time_free(db, user):  # noqa: F811
    """An 08:00 to 10:00 meeting is busy at 09:00 although it started before the day the plan covers."""
    _task(db, user, "Tax papers", due_at=_at(17))
    _event(db, user, "Early workshop", _at(8), _at(10))
    _event(db, user, "Breakfast", _at(7), _at(7, 45))  # over before the working day

    plan = day_plan.propose(db, user.id, BERLIN, now=NOW)

    assert _blocks(plan) == [("Time for: Tax papers", "10:15-11:00")]


def test_asking_again_offers_nothing_twice_and_a_skipped_block_stays_skipped(db, user):  # noqa: F811
    """The same blocks come back; an accepted one is an event, a skipped one is not offered again today."""
    for title in ("One", "Two", "Three"):
        _task(db, user, title, due_at=_at(17))
    first = day_plan.propose(db, user.id, BERLIN, now=NOW)
    assert [title for title, _when in _blocks(first)] == ["Time for: One", "Time for: Three", "Time for: Two"]

    planner = LocalPlannerService(db)
    planner.approve_suggestion(user.id, first.blocks[0]["id"])
    planner.dismiss_suggestion(user.id, first.blocks[1]["id"])
    _task(db, user, "Four", due_at=_at(17))
    again = day_plan.propose(db, user.id, BERLIN, now=NOW + timedelta(minutes=5))

    # "One" is an event at 09:00 now, "Two" keeps 11:00, and "Four" takes the stretch "Three" left.
    assert _blocks(again) == [("Time for: Four", "10:00-10:45"), ("Time for: Two", "11:00-11:45")]
    assert again.due == 4


def test_a_full_day_and_a_late_hour_leave_tasks_without_a_block(db, user):  # noqa: F811
    """What does not fit before the end of the working day is counted, not squeezed in."""
    for title in ("One", "Two"):
        _task(db, user, title, due_at=_at(17))
    _event(db, user, "Workshop", _at(9), _at(16, 45))

    plan = day_plan.propose(db, user.id, BERLIN, now=NOW)
    assert (_blocks(plan), plan.due, plan.without_room) == ([("Time for: One", "17:00-17:45")], 2, 1)

    evening = day_plan.propose(db, user.id, BERLIN, now=NOW.replace(hour=17, minute=0))
    assert evening.without_room == 1 and len(evening.blocks) == 1


def test_at_most_five_blocks_are_offered_and_the_day_is_the_users_own(db, user):  # noqa: F811
    """Late in Tokyo it is already tomorrow, where nothing is due; in Berlin five of seven get a block."""
    for index in range(7):
        _task(db, user, f"Task {index}", due_at=_at(17))
    tokyo = day_plan.propose(db, user.id, ZoneInfo("Asia/Tokyo"), now=datetime(2027, 1, 5, 16, 0, tzinfo=UTC))
    assert (tokyo.blocks, tokyo.due) == ([], 0)

    plan = day_plan.propose(db, user.id, BERLIN, now=NOW)
    assert (len(plan.blocks), plan.due, plan.without_room) == (day_plan.MAX_BLOCKS, 7, 0)


def test_the_route_plans_the_day_of_the_signed_in_user(client, db, user):  # noqa: F811
    """The blocks are listed with the other suggestions; an unknown time zone is refused."""
    today = utcnow().replace(hour=12, minute=0, second=0, microsecond=0)
    _task(db, user, "Tax papers", due_at=today - timedelta(days=1))

    refused = client.post("/api/planner/suggestions/day-plan", json={"timezone": "Mars/Olympus"})
    plan = client.post("/api/planner/suggestions/day-plan", json={"timezone": "UTC"})

    assert refused.status_code == 422
    assert plan.status_code == 200 and plan.json()["due"] == 1
    if plan.json()["blocks"]:  # none late in the UTC day, when no stretch is left
        listed = client.get("/api/planner/suggestions").json()
        assert plan.json()["blocks"][0]["id"] in [row["id"] for row in listed]
    else:
        assert plan.json()["without_room"] == 1


# --- Promises in sent mail ------------------------------------------------------------------


def _suggestions(db) -> list[models.PlannerSuggestion]:
    return db.query(models.PlannerSuggestion).order_by(models.PlannerSuggestion.id).all()


def test_a_promise_with_a_day_in_a_sent_mail_becomes_a_suggested_task(db, account):  # noqa: F811
    """The user's own sentence is the title, the day it names the due date; it is a suggestion, not a task."""
    body = "Hi Anna,\nI'll send you the figures tomorrow.\n\n> Can you send the figures?"
    sent.record(db, account, _item("<p1@me>", days_ago=0, body=body, recipients=("anna@example.org", "bo@example.org")))

    [row] = _suggestions(db)
    tomorrow = (utcnow() + timedelta(days=1)).date()
    assert (row.suggestion_type, row.status) == (
        models.PlannerSuggestionType.TASK,
        models.PlannerSuggestionStatus.PENDING,
    )
    assert (row.title, row.due_at.date(), row.user_id) == (
        "I'll send you the figures tomorrow.",
        tomorrow,
        account.user_id,
    )
    assert row.reason.startswith("You promised this to anna@example.org in a mail of ")
    assert db.query(models.PlannerTask).count() == 0
    # Read again from the Sent folder, the mail is known and offers nothing twice.
    assert sent.record(db, account, _item("<p1@me>", days_ago=0, body=body)) is None
    assert len(_suggestions(db)) == 1


def test_quoted_text_old_promises_and_plain_mail_offer_nothing(db, account):  # noqa: F811
    """Only the user's own words count, and a day that has passed is not worth a task."""
    sent.record(db, account, _item("<q@me>", days_ago=0, body="Thanks!\n\n> I'll send you the figures tomorrow."))
    sent.record(db, account, _item("<old@me>", days_ago=20, body="I'll send you the figures tomorrow."))
    sent.record(db, account, _item("<plain@me>", days_ago=0, body="Does Tuesday work?"))
    assert _suggestions(db) == []


def test_an_all_day_event_of_a_connected_calendar_leaves_the_day_free(db, user):  # noqa: F811
    """A synced all-day event took the whole working day, so Plan my day found no free time before 18:00."""
    _task(db, user, "Tax papers", due_at=_at(17))
    calendar = models.PlannerAccount(
        name="Google Calendar", provider=models.Provider.GOOGLE_CALENDAR, token="x", user_id=user.id, is_active=True
    )
    db.add(calendar)
    db.commit()
    fetched = [
        google.event_data("primary", {"id": event_id, "summary": event_id, "start": start, "end": end})
        for event_id, start, end in (
            ("birthday", {"date": "2027-01-06"}, {"date": "2027-01-07"}),
            (
                "stand-up",
                {"dateTime": "2027-01-06T09:30:00+01:00"},
                {"dateTime": "2027-01-06T10:00:00+01:00"},
            ),
        )
    ]
    sync = PlannerService(db)
    sync._sync_events(calendar, fetched, [])  # noqa: SLF001 - the storing step, without a fake Google
    db.commit()

    plan = day_plan.propose(db, user.id, BERLIN, now=NOW)

    assert _blocks(plan) == [("Time for: Tax papers", "10:15-11:00")]
    assert plan.without_room == 0


def test_a_synced_event_that_was_stored_as_timed_becomes_all_day_without_news(db, user):  # noqa: F811
    """The next sync corrects a stored row; that alone is no change an automation should hear of."""
    calendar = models.PlannerAccount(
        name="Outlook",
        provider=models.Provider.MICROSOFT_CALENDAR,
        token="x",
        user_id=user.id,
        is_active=True,
        last_sync_at=utcnow(),
    )
    db.add(calendar)
    db.flush()
    start, end = _at(0), _at(0, day=7)
    row = models.CalendarEvent(
        planner_account_id=calendar.id,
        external_id="c:1",
        summary="Holiday",
        start_time=start,
        end_time=end,
        location="",
    )
    db.add(row)
    db.commit()
    data = {"external_id": "c:1", "summary": "Holiday", "start_time": start, "end_time": end, "location": ""}
    pending: list = []

    PlannerService(db)._sync_events(calendar, [{**data, "all_day": True}], pending)  # noqa: SLF001

    assert row.all_day is True
    assert pending == []
