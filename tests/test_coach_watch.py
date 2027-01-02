"""A coach with a Polar watch: connecting it, runs and nights it recorded, and what the owner can take back."""

from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from coach_fixtures import at, drive, runner, sheet_values, weekly_values  # noqa: F401 - fixtures

from janus import config, models, security
from janus.agent_toolboxes.coaches import build_coach_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.coaches import questions as coach_questions
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import service as coach_service
from janus.coaches import status as coach_status
from janus.coaches import watch as coach_watch
from janus.coaches.service import CoachError
from janus.connectors import polar
from janus.services import user_deletion, watch_service

PASSWORD = "correct horse battery"


def exercise(day: int, minutes: int, number: int = 1, **more) -> dict:
    """An invented session in March 2027, spelled like Polar's list of exercises."""
    return {
        "id": f"run-{day}-{number}",
        "start_time": f"2027-03-{day:02d}T18:12:00",
        "start_time_utc_offset": 60,
        "duration": f"PT{minutes}M10.5S",
        "distance": minutes * 150,
        "heart_rate": {"average": 140, "maximum": 160},
        "sport": "RUNNING",
        "detailed_sport_info": "RUNNING",
        **more,
    }


def night(day: int, score: int | None = 80, hours: int = 7) -> dict:
    """An invented night that ended on a day in March 2027."""
    return {
        "date": f"2027-03-{day:02d}",
        "light_sleep": hours * 1800,
        "deep_sleep": hours * 900,
        "rem_sleep": hours * 900,
        "sleep_score": score,
        "heart_rate_samples": {"00:41": 50, "00:46": 54},
    }


class FakePolar:
    """Polar AccessLink in memory, behind ``httpx.request``."""

    def __init__(self) -> None:
        """Start without any recordings."""
        self.exercises: list = []
        self.nights: list = []
        self.status: dict[str, int] = {}
        self.calls: list[str] = []
        self.user_id = 4711

    def request(self, method, url, **options) -> httpx.Response:
        """Answer one request."""
        path = urlsplit(url).path
        call = f"{method} {path}"
        self.calls.append(call)
        status = self.status.get(call)
        if status:
            return httpx.Response(status)
        answers = {
            "POST /v2/oauth2/token": {"access_token": "polar-token", "x_user_id": self.user_id, "expires_in": 1},
            "POST /v3/users": {"polar-user-id": self.user_id},
            "GET /v3/exercises": self.exercises,
            "GET /v3/users/sleep": {"nights": self.nights},
        }
        if call in answers:
            if path.startswith("/v3"):
                assert options["headers"]["Authorization"] == "Bearer polar-token"
            return httpx.Response(200, json=answers[call])
        return httpx.Response(204)


@pytest.fixture
def fake_polar(monkeypatch) -> FakePolar:
    """A configured server and a fake Polar."""
    fake = FakePolar()
    monkeypatch.setattr(config.settings, "polar_client_id", "client")
    monkeypatch.setattr(config.settings, "polar_client_secret", "secret")
    monkeypatch.setattr(polar.httpx, "request", fake.request)
    return fake


def _with_watch(db, coach, sports=("running",)) -> models.Coach:
    watch_service.finish_sign_in(db, coach.user_id, "code", "https://janus.example/api/polar/callback")
    coach_watch.use(db, coach, list(sports), now=at(1, "08:00"))
    return coach


@pytest.fixture
def coach(db, runner, drive, fake_polar) -> models.Coach:  # noqa: F811
    """A running coach on the example sheet with a connected watch, started on Monday 1 March 2027."""
    return _with_watch(db, coach_service.create(db, runner.id, sheet_values(), now=at(1, "08:00")))


def _day(db, coach, day) -> models.CoachCheckin | None:
    return db.query(models.CoachCheckin).filter_by(coach_id=coach.id, day=date(2027, 3, day)).first()


def _question(db, coach, moment):
    return coach_status.get_info(db, coach, moment).question


# --- runs -------------------------------------------------------------------------------------------------------


def test_a_run_lands_in_the_sheet_before_anything_is_asked(db, coach, fake_polar, drive, monkeypatch):  # noqa: F811
    """The minutes do not wait for the evening question, and the question then only asks how it felt."""
    fake_polar.exercises = [exercise(2, 42)]
    coach_rhythm.run_due(db, now=at(2, "18:30"))

    assert (_day(db, coach, 2).status, _day(db, coach, 2).actual) == ("measured", 42)
    assert drive.cell("N4") == 42
    assert _question(db, coach, at(2, "18:30")) is None

    coach_rhythm.run_due(db, now=at(2, "19:30"))
    question = _question(db, coach, at(2, "19:30"))
    assert (question.kind, question.planned) == ("unit", 40)
    assert question.watch.model_dump() == {"minutes": 42, "km": 6.3, "pulse": 140, "time": "18:12"}
    asked = _day(db, coach, 2)
    monkeypatch.setattr(coach_rhythm, "open_question", lambda *args: asked)  # the inbox reads today's clock
    assert [title for _coach, _row, title in coach_questions.waiting(db, coach.user_id)] == ["How did it feel?"]

    coach_rhythm.answer(db, coach, date(2027, 3, 2), {"effort": "hard"}, now=at(2, "20:00"))
    row = _day(db, coach, 2)
    assert (row.status, row.actual, row.effort, row.result) == ("answered", 42, "hard", "as_planned")
    assert drive.cell("P4") == "Di 42/40 hard"


def test_a_skipped_question_keeps_the_minutes(db, coach, fake_polar, drive):  # noqa: F811
    """Skipping only leaves the effort unknown."""
    fake_polar.exercises = [exercise(2, 42)]
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    coach_rhythm.skip(db, coach, coach_rhythm.open_question(db, coach, at(2, "20:00")))

    week = coach_status.get_info(db, coach, at(3, "08:00")).week
    assert (week.actual, week.units_done, week.days[0].actual, week.days[0].effort) == (42, 1, 42, None)
    assert drive.cell("N4") == 42


def test_a_run_synced_after_the_question_fills_it_in(db, coach, fake_polar):
    """The watch may only sync while the question is already on the page."""
    coach_rhythm.run_due(db, now=at(2, "19:30"))
    assert _question(db, coach, at(2, "19:30")).watch is None
    fake_polar.exercises = [exercise(2, 30)]
    coach_rhythm.run_due(db, now=at(2, "19:45"))

    assert _question(db, coach, at(2, "19:45")).watch.minutes == 30
    assert (_day(db, coach, 2).status, _day(db, coach, 2).result) == ("open", "shorter")


def test_what_the_owner_reported_is_never_overwritten(db, coach, fake_polar):
    """A report made before the watch synced wins, and so does a correction afterwards."""
    coach_rhythm.answer(db, coach, date(2027, 3, 2), {"result": "shorter", "actual": 20}, now=at(2, "17:00"))
    fake_polar.exercises = [exercise(2, 42), exercise(4, 45)]
    coach_rhythm.run_due(db, now=at(4, "18:30"))
    assert (_day(db, coach, 2).actual, _day(db, coach, 2).watch_amount) == (20, None)

    coach_rhythm.answer(db, coach, date(2027, 3, 4), {"result": "shorter", "actual": 25}, now=at(4, "20:00"))
    fake_polar.exercises.append(exercise(4, 10, number=2))
    coach_rhythm.run_due(db, now=at(4, "21:00"))
    assert _day(db, coach, 4).actual == 25
    assert coach_status.get_info(db, coach, at(4, "21:00")).week.days[1].watch is None


def test_a_report_of_the_same_amount_is_the_owners_too(db, coach, fake_polar):
    """Confirming the measured amount by hand ends the watch's say over that day."""
    fake_polar.exercises = [exercise(2, 40)]
    coach_rhythm.run_due(db, now=at(2, "19:30"))
    coach_rhythm.answer(db, coach, date(2027, 3, 2), {"result": "as_planned", "actual": 40}, now=at(2, "20:00"))
    fake_polar.exercises.append(exercise(2, 10, number=2))
    coach_rhythm.run_due(db, now=at(2, "21:00"))
    assert _day(db, coach, 2).actual == 40


def test_two_runs_a_day_add_up_and_other_sports_do_not_count(db, coach, fake_polar):
    """Only the chosen sports count, also when they are changed later."""
    ride = exercise(2, 60, number=3, detailed_sport_info="ROAD_BIKING")
    fake_polar.exercises = [exercise(2, 20), exercise(2, 25, number=2), ride]
    coach_rhythm.run_due(db, now=at(2, "18:30"))
    assert _day(db, coach, 2).actual == 45

    coach_watch.use(db, coach, ["cycling"], now=at(2, "18:40"))
    assert _day(db, coach, 2).actual == 60


def test_a_wrong_run_goes_and_does_not_come_back(db, coach, fake_polar, drive):  # noqa: F811
    """A refused run leaves the sheet, and the coach asks as if there had been none."""
    fake_polar.exercises = [exercise(2, 42)]
    coach_rhythm.run_due(db, now=at(2, "19:30"))
    coach_watch.refuse(db, coach, date(2027, 3, 2), now=at(2, "19:35"))

    assert drive.cell("N4") is None
    assert drive.cell("P4") is None
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    question = _question(db, coach, at(2, "20:00"))
    assert (question.planned, question.watch) == (40, None)
    with pytest.raises(CoachError, match="Say how it went"):
        coach_rhythm.answer(db, coach, date(2027, 3, 2), {"effort": "easy"}, now=at(2, "20:05"))
    with pytest.raises(CoachError, match="no recorded run"):
        coach_watch.refuse(db, coach, date(2027, 3, 2), now=at(2, "20:05"))

    coach_rhythm.answer(db, coach, date(2027, 3, 2), {"result": "as_planned"}, now=at(2, "20:10"))
    assert drive.cell("N4") == 40


def test_a_wrong_run_on_a_rest_day_leaves_nothing(db, coach, fake_polar):
    """A day without a plan goes back to being no day at all."""
    fake_polar.exercises = [exercise(3, 20)]
    coach_rhythm.run_due(db, now=at(3, "18:30"))
    coach_watch.refuse(db, coach, date(2027, 3, 3), now=at(3, "18:40"))
    coach_rhythm.run_due(db, now=at(3, "20:00"))
    assert _day(db, coach, 3) is None


def test_a_run_on_a_rest_day_is_asked_about(db, coach, fake_polar):
    """How it felt counts for the week, planned or not."""
    fake_polar.exercises = [exercise(3, 20)]
    coach_rhythm.run_due(db, now=at(3, "20:00"))
    question = _question(db, coach, at(3, "20:00"))
    assert (question.kind, question.planned, question.watch.minutes) == ("unit", None, 20)


def test_a_run_during_complaints_asks_about_them(db, coach, fake_polar):
    """While the plan is held back, the complaints are the only question."""
    coach.on_hold_since = date(2027, 3, 2)
    fake_polar.exercises = [exercise(3, 20)]
    coach_rhythm.run_due(db, now=at(3, "20:00"))
    assert _question(db, coach, at(3, "20:00")).kind == "hold"


def test_ignored_questions_stop_but_the_minutes_go_on(db, coach, fake_polar):
    """After three ignored questions the coach is quiet; a measured day is not one of them."""
    fake_polar.exercises = [exercise(day, 30) for day in (1, 2, 3, 4, 5)]
    for day in (1, 2, 3, 4, 5):
        coach_rhythm.run_due(db, now=at(day, "20:00"))
    statuses = [_day(db, coach, day).status for day in (1, 2, 3, 4, 5)]
    assert statuses == ["expired", "expired", "open", "measured", "measured"]
    assert coach_status.get_info(db, coach, at(5, "21:00")).week.actual == 150


def test_a_closed_week_is_left_alone(db, coach, fake_polar):
    """A run synced after the verdict changes nothing, and cannot be refused either."""
    coach_rhythm.answer(
        db, coach, date(2027, 3, 7), {"result": "as_planned", "sleep": "good", "stress": "low"}, now=at(7, "20:00")
    )
    fake_polar.exercises = [exercise(4, 45)]
    coach_rhythm.run_due(db, now=at(8, "08:00"))
    assert _day(db, coach, 4) is None
    with pytest.raises(CoachError, match="closed"):
        coach_watch.refuse(db, coach, date(2027, 3, 4), now=at(8, "08:00"))


def test_a_habit_counts_its_units_by_the_watch(db, runner, fake_polar):  # noqa: F811
    """A coach without fixed days counts recorded days, and kilometres where that is its unit."""
    values = weekly_values(name="Walk", unit="km", unit_amount=3)
    walks = _with_watch(db, coach_service.create(db, runner.id, values, now=at(1, "08:00")), ["walking"])
    fake_polar.exercises = [exercise(2, 30, detailed_sport_info="NORDIC_WALKING")]
    coach_rhythm.run_due(db, now=at(2, "20:00"))

    row = _day(db, walks, 2)
    assert (row.actual, row.planned, row.status) == (4.5, 3, "open")
    assert coach_status.get_info(db, walks, at(2, "20:00")).week.units_done == 1


# --- sleep -----------------------------------------------------------------------------------------------------


def _close_week(db, coach, **values):
    return coach_rhythm.answer(
        db, coach, date(2027, 3, 7), {"result": "as_planned", "stress": "high", **values}, now=at(7, "20:00")
    )


@pytest.mark.parametrize(
    ("nights", "quality"),
    [
        ([night(day, 75) for day in range(1, 8)], "good"),
        ([night(day, 60) for day in range(1, 5)], "medium"),
        ([night(day, 40) for day in range(1, 5)], "bad"),
        ([night(day, None, hours=5) for day in range(1, 5)], "bad"),
        ([night(day, None, hours=8) for day in range(1, 5)], "good"),
        ([night(day, 40) for day in range(1, 4)], None),
    ],
)
def test_the_nights_answer_the_sleep_question(db, coach, fake_polar, nights, quality):
    """Four nights are enough; with fewer the coach asks."""
    fake_polar.nights = nights
    coach_rhythm.run_due(db, now=at(7, "20:00"))
    question = _question(db, coach, at(7, "20:00"))
    assert question.kind == "week"
    assert (question.sleep.quality, question.sleep.pulse) == (quality, 52)


def test_measured_bad_sleep_with_high_stress_makes_the_week_yellow(db, coach, fake_polar):
    """The verdict uses the nights, but what the owner says themselves wins."""
    fake_polar.nights = [night(day, 40) for day in range(1, 8)]
    coach_rhythm.run_due(db, now=at(7, "19:00"))
    assert _close_week(db, coach).reasons == ["tired"]


def test_the_owners_own_word_on_sleep_wins(db, coach, fake_polar):
    """A reported good week is not turned into a bad one."""
    fake_polar.nights = [night(day, 40) for day in range(1, 8)]
    coach_rhythm.run_due(db, now=at(7, "19:00"))
    assert _close_week(db, coach, sleep="good").light == "green"


# --- reading Polar ---------------------------------------------------------------------------------------------


def test_reads_both_spellings_and_skips_what_it_cannot_read(fake_polar):
    """Polar spells fields with dashes or underscores, and one odd entry must not hide the others."""
    dashed = {
        "id": "a",
        "start-time": "2027-03-02T06:00:00.000",
        "duration": "PT1H2M",
        "detailed-sport-info": "TRAIL_RUNNING",
        "heart-rate": {"average": 150},
    }
    fake_polar.exercises = [dashed, {"id": "b"}, None, {**dashed, "id": "c", "duration": "later"}]
    (found,) = polar.exercises("polar-token")
    assert (found.seconds, found.sport, found.pulse, found.metres) == (3720, "TRAIL_RUNNING", 150, None)
    fake_polar.nights = [{"date": "2027-03-02"}, {"date": "never", "light_sleep": 60}, night(3)]
    assert [entry.day for entry in polar.nights("polar-token")] == [date(2027, 3, 3)]


def test_reads_rarely_and_forgets_old_recordings(db, coach, fake_polar):
    """Runs every ten minutes, nights every three hours, and nothing older than sixty days."""
    fake_polar.calls.clear()
    for clock in ("10:00", "10:05", "10:10", "13:00"):
        coach_rhythm.run_due(db, now=at(2, clock))
    assert fake_polar.calls.count("GET /v3/exercises") == 3
    assert fake_polar.calls.count("GET /v3/users/sleep") == 2

    fake_polar.exercises, fake_polar.nights = [exercise(2, 30)], [night(2)]
    coach_rhythm.run_due(db, now=at(2, "18:00"))
    assert db.query(models.WatchRun).count() == db.query(models.WatchNight).count() == 1
    fake_polar.exercises, fake_polar.nights = [], []
    coach_rhythm.run_due(db, now=at(2, "18:00") + timedelta(days=61))
    assert db.query(models.WatchRun).count() == db.query(models.WatchNight).count() == 0


@pytest.mark.parametrize("trouble", ["refused", "paused"])
def test_old_recordings_go_without_polar_or_an_active_coach(db, coach, fake_polar, trouble):
    """Health data does not outlive its sixty days because nothing new is read."""
    fake_polar.exercises, fake_polar.nights = [exercise(2, 30)], [night(2)]
    coach_rhythm.run_due(db, now=at(2, "18:30"))
    if trouble == "paused":
        coach_service.update(db, coach, {"status": "paused"})
    fake_polar.status["GET /v3/exercises"] = 401
    coach_rhythm.run_due(db, now=at(2, "18:30") + timedelta(days=61))
    assert db.query(models.WatchRun).count() == db.query(models.WatchNight).count() == 0


@pytest.mark.parametrize(
    ("status", "message"), [(401, "Connect Polar again"), (403, "consent"), (429, "busy"), (418, "418")]
)
def test_a_failure_is_shown_and_retried(db, coach, fake_polar, status, message):
    """The coach goes on without the watch and says why."""
    fake_polar.status["GET /v3/exercises"] = status
    coach_rhythm.run_due(db, now=at(2, "19:30"))
    assert message in coach_status.get_info(db, coach, at(2, "19:30")).watch.sync_error
    assert _question(db, coach, at(2, "19:30")).planned == 40

    fake_polar.status.clear()
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    assert coach_status.get_info(db, coach, at(2, "20:00")).watch.sync_error is None


def test_without_nights_the_runs_still_count(db, coach, fake_polar):
    """An owner may not have agreed to share their sleep."""
    fake_polar.status["GET /v3/users/sleep"] = 403
    fake_polar.exercises = [exercise(2, 42)]
    coach_rhythm.run_due(db, now=at(2, "18:30"))
    assert _day(db, coach, 2).actual == 42


def test_an_unreachable_polar_is_explained(fake_polar, monkeypatch):
    """A network error becomes a message for the owner, as does an answer that is not JSON."""

    def unreachable(*args, **options):
        raise httpx.ConnectError("no")

    monkeypatch.setattr(polar.httpx, "request", unreachable)
    with pytest.raises(polar.PolarError, match="could not be reached"):
        polar.exercises("polar-token")
    monkeypatch.setattr(polar.httpx, "request", lambda *args, **options: httpx.Response(200, text="<html>"))
    with pytest.raises(polar.PolarError, match="cannot read"):
        polar.exercises("polar-token")
    monkeypatch.setattr(polar.httpx, "request", lambda *args, **options: httpx.Response(200, json=[]))
    with pytest.raises(polar.PolarError, match="cannot read"):
        polar.sign_in("code", "https://janus.example")


# --- connect, stop, delete -------------------------------------------------------------------------------------


def test_the_token_is_encrypted(db, coach):
    """Nothing in the table gives access on its own."""
    stored = db.query(models.WatchConnection).one()
    assert "polar-token" not in stored.credentials
    stored.credentials = "broken"
    db.commit()
    coach_rhythm.run_due(db, now=at(2, "10:00"))
    assert "Connect Polar again" in stored.sync_error


def test_the_last_coach_to_stop_disconnects_the_watch(db, runner, coach, fake_polar):  # noqa: F811
    """What was filled in stays with the coach; everything else goes, here and at Polar."""
    other = coach_service.create(db, runner.id, weekly_values(name="Bike"), now=at(1, "08:00"))
    coach_watch.use(db, other, ["cycling"], now=at(1, "08:00"))
    fake_polar.exercises, fake_polar.nights = [exercise(2, 42)], [night(2)]
    coach_rhythm.run_due(db, now=at(2, "18:30"))

    coach_watch.use(db, other, [])
    assert "DELETE /v3/users/4711" not in fake_polar.calls
    fake_polar.status["DELETE /v3/users/4711"] = 500  # Polar's trouble must not keep the data here
    coach_watch.use(db, coach, [])
    assert "DELETE /v3/users/4711" in fake_polar.calls
    for model in (models.WatchConnection, models.WatchRun, models.WatchNight):
        assert db.query(model).count() == 0
    row = _day(db, coach, 2)
    assert (row.status, row.actual, row.watch_amount) == ("answered", 42, None)
    with pytest.raises(CoachError, match="Connect Polar first"):
        coach_watch.use(db, coach, ["running"])


def test_another_polar_account_starts_empty(db, coach, fake_polar):
    """Runs of the earlier account do not count for the new one."""
    fake_polar.exercises = [exercise(2, 42)]
    coach_rhythm.run_due(db, now=at(2, "18:30"))
    fake_polar.user_id = 4712
    watch_service.finish_sign_in(db, coach.user_id, "code", "https://janus.example")
    assert db.query(models.WatchRun).count() == 0


def test_deleting_the_owner_deletes_the_watch(db, runner, coach, fake_polar):  # noqa: F811
    """SQLite may hand the id to the next user."""
    fake_polar.exercises = [exercise(2, 42)]
    coach_rhythm.run_due(db, now=at(2, "18:30"))
    user_deletion.delete_user(db, runner)
    assert db.query(models.WatchConnection).count() == db.query(models.WatchRun).count() == 0
    assert "DELETE /v3/users/4711" in fake_polar.calls


def test_the_watch_is_only_offered_where_it_can_be_used(db, runner, coach, fake_polar, monkeypatch):  # noqa: F811
    """Not without a Polar client, not for pages, and at once only for a plan in a sheet."""

    def state(values):
        made = coach_service.create(db, runner.id, values, now=at(1, "08:00"))
        found = coach_status.get_info(db, made, at(1, "08:00")).watch
        return found and found.state

    assert state(sheet_values()) == "offer"
    assert state(weekly_values()) == "off"
    assert state(weekly_values(unit="pages")) is None
    pages = coach_service.list_coaches(db, runner.id)[-1]
    with pytest.raises(CoachError, match="minutes or kilometres"):
        coach_watch.use(db, pages, ["running"])
    watch_service.disconnect(db, runner.id)
    monkeypatch.setattr(config.settings, "polar_client_id", "")
    assert state(sheet_values()) is None


def test_the_chat_tool_sees_the_minutes_but_no_health_data(db, runner, coach, fake_polar, monkeypatch):  # noqa: F811
    """A model may sit in a cloud: pulse, sleep, distance and times stay here."""
    fake_polar.exercises, fake_polar.nights = [exercise(2, 42)], [night(2)]
    coach_rhythm.run_due(db, now=at(2, "20:00"))
    info = coach_status.get_info(db, coach, at(2, "20:00"))
    assert info.watch.sleep.pulse == 52
    monkeypatch.setattr(coach_status, "get_info", lambda *args, **options: info)

    (tool,) = build_coach_tools(ToolContext(db=db, user=runner))
    answer = tool.invoke({})["coaches"][0]
    assert answer["week"]["days"][0]["actual"] == 42
    for word in ("watch", "pulse", "sleep", "18:12", "6.3"):
        assert word not in str(answer)


# --- the API ---------------------------------------------------------------------------------------------------


@pytest.fixture
def signed_in(client, db, fake_polar):
    """A browser signed in as an owner with one coach."""
    user = models.User(username="watched", hashed_password=security.security_service.get_password_hash(PASSWORD))
    db.add(user)
    db.commit()
    coach_service.create(db, user.id, weekly_values())
    response = client.post("/api/auth/login", json={"username": "watched", "password": PASSWORD})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


def _state(client, coach_id) -> str:
    url = client.get("/api/polar/auth-url", params={"coach_id": coach_id}).json()["url"]
    assert url.startswith("https://flow.polar.com/oauth2/authorization?")
    query = parse_qs(urlsplit(url).query)
    assert query["redirect_uri"][0].endswith("/api/polar/callback")
    return query["state"][0]


def _return(client, **query) -> str:
    return client.get("/api/polar/callback", params=query, follow_redirects=False).headers["location"].split("=")[-1]


def test_connect_choose_sports_refuse_and_stop_over_the_api(signed_in, fake_polar):
    """The whole way of a watch, as the page walks it."""
    (coach,) = signed_in.get("/api/coaches").json()["coaches"]
    path = f"/api/coaches/{coach['id']}"
    assert coach["watch"]["state"] == "off"

    state = _state(signed_in, coach["id"])
    assert _return(signed_in, state=state, code="code") == "connected"
    assert _return(signed_in, state=state, code="code") == "expired"

    started = f"{coach['today']}T00:05:00"
    fake_polar.exercises = [{**exercise(1, 25), "start_time": started}]
    refreshed = signed_in.post(f"{path}/refresh").json()
    assert refreshed["watch"]["sports"] == ["running", "trail_running"]
    assert (refreshed["watch"]["last_run_day"], refreshed["watch"]["last_run_time"]) == (coach["today"], "00:05")
    assert refreshed["week"]["days"][0]["watch"]["minutes"] == 25

    assert signed_in.post(f"{path}/days/{coach['today']}/wrong-run").json()["week"]["days"] == []
    assert signed_in.post(f"{path}/days/{coach['today']}/wrong-run").status_code == 409
    assert signed_in.put(f"{path}/watch", json={"sports": ["chess"]}).status_code == 422
    assert signed_in.put(f"{path}/watch", json={"sports": ["cycling"]}).json()["watch"]["sports"] == ["cycling"]
    assert signed_in.put(f"{path}/watch", json={"sports": []}).json()["watch"]["connected"] is False


def test_deleting_the_last_coach_disconnects_the_watch(signed_in, fake_polar, db):
    """Otherwise nothing on the page could end the access any more."""
    (coach,) = signed_in.get("/api/coaches").json()["coaches"]
    assert _return(signed_in, state=_state(signed_in, coach["id"]), code="code") == "connected"
    assert signed_in.delete(f"/api/coaches/{coach['id']}").status_code == 204
    assert db.query(models.WatchConnection).count() == 0


def test_a_sign_in_that_fails_says_so(signed_in, fake_polar, db):
    """Refused, without a code, for a deleted coach, refused by Polar, or started by somebody else."""
    (coach,) = signed_in.get("/api/coaches").json()["coaches"]
    assert _return(signed_in, error="access_denied") == "denied"
    assert _return(signed_in, state=_state(signed_in, coach["id"])) == "expired"
    fake_polar.status["POST /v2/oauth2/token"] = 400
    assert _return(signed_in, state=_state(signed_in, coach["id"]), code="code") == "failed"

    stranger = models.User(username="stranger", hashed_password="x")
    db.add(stranger)
    db.commit()
    theirs = coach_service.create(db, stranger.id, weekly_values())
    url = watch_service.begin_sign_in(db, theirs, "https://janus.example/api/polar/callback")
    assert _return(signed_in, state=parse_qs(urlsplit(url).query)["state"][0], code="code") == "expired"
    assert signed_in.get("/api/polar/auth-url", params={"coach_id": theirs.id}).status_code == 404

    gone = _state(signed_in, coach["id"])
    signed_in.delete(f"/api/coaches/{coach['id']}")
    assert _return(signed_in, state=gone, code="code") == "expired"


def test_without_a_client_nothing_can_be_connected(signed_in, monkeypatch):
    """The operator reads what to set in the connection settings."""
    (coach,) = signed_in.get("/api/coaches").json()["coaches"]
    monkeypatch.setattr(config.settings, "polar_client_id", "")
    assert signed_in.get("/api/polar/auth-url", params={"coach_id": coach["id"]}).status_code == 400
    setup = signed_in.get("/api/connections").json()["polar"]
    assert setup["configured"] is False
    assert setup["redirect_uri"].endswith("/api/polar/callback")
