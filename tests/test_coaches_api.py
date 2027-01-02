"""The coach endpoints, the inbox item, the chat tool, and what happens around them (deletion, worker, migration)."""

import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from coach_fixtures import SHEET_ID, FakeDrive, drive, weekly_values  # noqa: F401 - fixtures
from sqlalchemy import create_engine, inspect, text

from alembic import command
from janus import models, security, startup
from janus.agent_toolboxes import coaches as coach_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import service as coach_service
from janus.coaches import sheet as coach_sheet
from janus.services import inbox_service

PASSWORD = "coach-pass-1234"
TODAY = datetime.now(UTC).date()
MONDAY = coach_service.monday_of(TODAY)


def _user(db, username, **more) -> models.User:
    user = models.User(username=username, hashed_password=security.security_service.get_password_hash(PASSWORD), **more)
    db.add(user)
    db.commit()
    return user


def _login(client, username):
    response = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


@pytest.fixture
def signed_in(client, db):
    """The owner's session."""
    _user(db, "coached")
    return _login(client, "coached")


@pytest.fixture
def this_week(drive) -> FakeDrive:  # noqa: F811
    """The example plan moved to this week, with a unit on every day."""
    for index, row in enumerate(drive.tabs["Year"][3:6]):
        start = MONDAY + timedelta(weeks=index)
        row[1] = f"{start:%d.%m.%Y}"
        row[4:11] = [40] * 7
    return drive


def _start_on_sheet(client) -> dict:
    preview = client.get("/api/coaches/sheets/preview", params={"file": SHEET_ID}).json()
    payload = {
        "name": "Running",
        "goal": "Run 20 km",
        "source": "sheet",
        "sheet_id": preview["id"],
        "sheet_title": preview["title"],
        "sheet_tab": preview["tab"],
        "sheet_columns": preview["columns"],
    }
    response = client.post("/api/coaches", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_from_the_sheet_to_the_first_report(signed_in, this_week):
    """From the sheet to the first report."""
    preview = signed_in.get("/api/coaches/sheets/preview", params={"file": SHEET_ID}).json()
    assert (preview["tab"], preview["weeks"], preview["labels"]["E"]) == ("Year", 3, "Mo (min)")

    coach = _start_on_sheet(signed_in)
    assert (coach["sheet_title"], coach["writes_reports"], coach["can_report_today"]) == ("Running 2027", True, True)
    assert (coach["week"]["planned"], coach["week"]["units_planned"], coach["week"]["note"]) == (280, 7, "Easy running")
    overview = signed_in.get("/api/coaches").json()
    assert (overview["google_connected"], overview["drive_allowed"]) == (False, False)

    url = f"/api/coaches/{coach['id']}/days/{TODAY}"
    assert signed_in.put(url, json={"result": "shorter"}).status_code == 409
    reported = signed_in.put(url, json={"result": "shorter", "actual": 30, "effort": "easy"}).json()
    day = next(day for day in reported["week"]["days"] if day["day"] == str(TODAY))
    assert (day["planned"], day["actual"], day["effort"]) == (40, 30, "easy")
    assert this_week.cell("N4") == 30


def test_a_tab_without_a_plan_says_why(signed_in, this_week):
    """A tab without a plan says why."""
    data = signed_in.get("/api/coaches/sheets/preview", params={"file": SHEET_ID, "tab": "Rules"}).json()
    assert data["columns"] is None and data["error"] == coach_sheet.NO_COLUMNS
    assert signed_in.get("/api/coaches/sheets/preview", params={"file": SHEET_ID, "tab": "X"}).status_code == 502
    this_week.failing = "Google is busy right now."
    response = signed_in.get("/api/coaches/sheets/preview", params={"file": SHEET_ID})
    assert (response.status_code, response.json()["detail"]) == (502, "Google is busy right now.")


def test_sheets_need_the_drive_permission(signed_in):
    """Sheets need the drive permission."""
    response = signed_in.get("/api/coaches/sheets", params={"q": "plan"})
    assert response.status_code == 502 and "Settings → Connections" in response.json()["detail"]


def test_settings_pause_refresh_and_delete(signed_in, this_week):
    """Settings pause refresh and delete."""
    coach = _start_on_sheet(signed_in)
    url = f"/api/coaches/{coach['id']}"
    changed = signed_in.patch(url, json={"goal": None, "name": None, "ask_at": "18:00", "status": "paused"}).json()
    assert (changed["goal"], changed["name"], changed["ask_at"], changed["status"]) == (
        None,
        "Running",
        "18:00",
        "paused",
    )
    assert signed_in.patch(url, json={"ask_at": "later"}).status_code in (409, 422)

    this_week.put("E4", 10)
    assert signed_in.post(f"{url}/refresh").json()["week"]["planned"] == 250
    assert signed_in.delete(url).status_code == 204
    assert signed_in.get("/api/coaches").json()["coaches"] == []


def test_verdict_and_undo_over_the_api(signed_in, this_week, db):
    """Verdict and undo over the API."""
    coach_id = _start_on_sheet(signed_in)["id"]
    coach = db.get(models.Coach, coach_id)
    coach.may_shorten = False
    db.commit()
    review = coach_rhythm.close_week(db, coach, coach_service.week_of(db, coach, TODAY), coach_service.naive(None))
    review.light, review.cut_percent, review.cut_status = "yellow", 20, "suggested"
    db.commit()

    url = f"/api/coaches/{coach_id}"
    assert signed_in.post(f"{url}/reviews/999/apply").status_code == 404
    info = signed_in.post(f"{url}/reviews/{review.id}/apply").json()
    assert info["reviews"][0]["cut_status"] == "done"
    assert info["next_week"]["days"][0]["planned_before"] == 40 and this_week.cell("E5") == 30

    assert signed_in.post(f"{url}/changes/999/undo").status_code == 404
    first = next(change for change in info["changes"] if change["day"] == str(MONDAY + timedelta(weeks=1)))
    signed_in.post(f"{url}/changes/{first['id']}/undo")
    assert (this_week.cell("E5"), this_week.cell("F5")) == (40, 30)


def test_another_users_coach_looks_like_a_missing_one(signed_in, db):
    """Another users coach looks like a missing one."""
    stranger = _user(db, "stranger")
    coach = coach_service.create(db, stranger.id, weekly_values())
    url = f"/api/coaches/{coach.id}"
    for response in (
        signed_in.patch(url, json={"name": "Mine"}),
        signed_in.post(f"{url}/skip"),
        signed_in.post(f"{url}/hold", json={"gone": True}),
        signed_in.put(f"{url}/days/{TODAY}", json={"result": "dropped"}),
        signed_in.delete(url),
    ):
        assert response.status_code == 404


def _asked(db, username="coached", kind="unit") -> tuple[models.Coach, models.CoachCheckin]:
    user = db.query(models.User).filter_by(username=username).one()
    coach = coach_service.create(db, user.id, weekly_values())
    row = models.CoachCheckin(coach_id=coach.id, user_id=user.id, day=TODAY, kind=kind, planned=20)
    db.add(row)
    db.commit()
    return coach, row


def test_the_question_is_in_the_inbox_and_can_be_skipped_there(signed_in, db):
    """The question is in the inbox and can be skipped there."""
    _coach, row = _asked(db)
    item = signed_in.get("/api/inbox").json()["items"][0]
    assert (item["kind"], item["title"], item["summary"], item["open_url"], item["actions"]) == (
        "coach_question",
        "How did it go today?",
        "Guitar",
        "/coaches",
        ["dismiss"],
    )
    assert signed_in.post(f"/api/inbox/coach_question/{row.id}/dismiss").status_code == 204
    assert signed_in.post(f"/api/inbox/coach_question/{row.id}/dismiss").status_code == 404
    assert signed_in.get("/api/inbox").json()["items"] == []


def test_a_paused_coach_is_not_in_the_inbox(signed_in, db):
    """A paused coach is not in the inbox."""
    coach, _row = _asked(db)
    coach.status = "paused"
    db.commit()
    assert inbox_service.InboxService(db).list_items(db.get(models.User, coach.user_id)) == []


def test_skip_and_hold_over_the_api(signed_in, db):
    """Skip and hold over the API."""
    coach, row = _asked(db, kind="hold")
    coach.on_hold_since = TODAY
    db.commit()
    url = f"/api/coaches/{coach.id}"
    assert signed_in.post(f"{url}/hold", json={"gone": True, "full_plan": True}).json()["on_hold_since"] is None
    db.refresh(row)
    assert (row.status, row.complaints) == ("answered", False)
    row.status = "open"
    db.commit()
    assert signed_in.post(f"{url}/skip").json()["question"] is None
    assert signed_in.post(f"{url}/skip").status_code == 200, "skipping twice is harmless"


def test_the_chat_tool_reads_only_the_owners_coaches(db):
    """The chat tool reads only the owner's coaches."""
    owner, stranger = _user(db, "coached"), _user(db, "stranger")
    coach_service.create(db, owner.id, weekly_values())
    coach_service.create(db, stranger.id, weekly_values(name="Secret"))
    (tool,) = coach_toolbox.build_coach_tools(ToolContext(db=db, user=owner))
    assert [coach["name"] for coach in tool.invoke({})["coaches"]] == ["Guitar"]


def test_deleting_a_user_deletes_their_coaches(client, db):
    """Deleting a user deletes their coaches."""
    _user(db, "boss", is_admin=True)
    _user(db, "coached")
    _asked(db)
    _login(client, "boss")
    assert client.delete("/api/auth/users/coached").status_code == 200
    assert db.query(models.Coach).count() + db.query(models.CoachCheckin).count() == 0


def test_the_worker_checks_coaches_beside_the_triggers(client, monkeypatch):
    """The worker checks coaches beside the triggers."""
    started, release = threading.Event(), threading.Event()

    def run_due(db, now=None):
        started.set()
        release.wait(5)
        raise RuntimeError("broken")

    monkeypatch.setattr(coach_rhythm, "run_due", run_due)
    thread = startup._start_coach_checks()
    assert started.wait(5)
    assert startup._start_coach_checks() is None  # the previous pass still runs
    release.set()
    thread.join(5)
    monkeypatch.setattr(coach_rhythm, "run_due", lambda db, now=None: None)
    again = startup._start_coach_checks()
    assert again is not None, "a failure does not stop the next pass"
    again.join(5)


def test_migration_adds_and_removes_the_tables(tmp_path):
    """Migration adds and removes the tables."""
    database_url = f"sqlite:///{tmp_path / 'coaches.db'}"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    tracked = (models.Coach, models.CoachCheckin, models.CoachReview, models.CoachChange)
    tracked += (models.WatchConnection, models.WatchRun, models.WatchNight)
    tables = {model.__tablename__ for model in tracked}
    engine = create_engine(database_url)
    try:
        command.upgrade(config, "d4f8b1e6a2c9")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO users (username, hashed_password, is_admin, session_generation) "
                    "VALUES ('u', 'x', 0, 0)"
                )
            )
        command.upgrade(config, "b6d0f4c8e2a5")  # the revision that last changed one of these tables
        found = inspect(engine)
        assert tables <= set(found.get_table_names())
        for model in tracked:
            columns = {column["name"]: column["nullable"] for column in found.get_columns(model.__tablename__)}
            assert columns == {column.name: column.nullable for column in model.__table__.columns}
            assert {index["name"] for index in found.get_indexes(model.__tablename__)} == {
                index.name for index in model.__table__.indexes
            }
        command.downgrade(config, "d4f8b1e6a2c9")
        assert not tables & set(inspect(engine).get_table_names())
        with engine.connect() as conn:
            assert conn.execute(text("SELECT username FROM users")).scalar() == "u"
    finally:
        engine.dispose()
