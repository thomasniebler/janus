"""The endpoints for where the tasks live, and for ticking off reminders."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest

from janus import config, models, security
from janus.connectors.task_lists import TaskListError
from janus.services import (
    microsoft_connect_service,
    oauth_connection_service,
    task_backends,
    task_refresh,
    task_sending,
)
from janus.time_utils import utcnow

GOOGLE = task_backends.GOOGLE


@pytest.fixture
def owner(client, db, monkeypatch):
    """A signed-in user on a server with a Google client and no Microsoft one."""
    monkeypatch.setattr(config.settings, "google_client_id", "id")
    monkeypatch.setattr(config.settings, "google_client_secret", "secret")
    monkeypatch.setattr(config.settings, "microsoft_client_id", "")
    monkeypatch.setattr(task_refresh, "request", lambda db, user_id: False)
    monkeypatch.setattr(task_sending, "request_send", lambda user_id: None)
    user = models.User(username="owner", hashed_password=security.security_service.get_password_hash("pw"))
    db.add(user)
    db.commit()
    response = client.post("/api/auth/login", json={"username": "owner", "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return user


@pytest.fixture
def remote(monkeypatch):
    """The service behind every sign-in, with no tasks yet."""
    service = MagicMock(has_subtasks=True)
    service.open_tasks.return_value = []
    monkeypatch.setattr(task_backends, "client", lambda *args: service)
    return service


def _connect(db, user, *scopes):
    oauth_connection_service.upsert_connection(
        db, user.id, GOOGLE, account_email="me@example.org", credentials="{}", scopes=list(scopes)
    )
    db.commit()


def test_only_places_this_server_can_reach_are_offered(client, db, owner):
    """Google is offered before it is connected; Microsoft is not set up here."""
    data = client.get("/api/planner/task-backends").json()
    assert data["chosen"] is None
    assert [(option["id"], option["access"]) for option in data["options"]] == [("local", "write"), ("google", "none")]

    _connect(db, owner, task_backends.REMOTE[GOOGLE].read_scope)
    google = client.get("/api/planner/task-backends").json()["options"][1]
    assert (google["access"], google["account"]) == ("read", "me@example.org")


def test_choosing_a_place_moves_the_tasks_and_new_ones_go_there(client, db, owner, remote):
    """The answer already counts the moved tasks as unsent, and the list names their place."""
    _connect(db, owner, task_backends.REMOTE[GOOGLE].write_scope)
    client.post("/api/planner/local/tasks", json={"title": "Old"})
    answer = client.put("/api/planner/task-backend", json={"backend": "google", "move": True})
    assert answer.status_code == 200
    assert (answer.json()["chosen"], answer.json()["unsent"]) == ("google", 1)
    client.post("/api/planner/local/tasks", json={"title": "New"})
    tasks = client.get("/api/planner/tasks").json()
    assert {(task["title"], task["backend"], task["source_label"]) for task in tasks} == {
        ("Old", "google", "Google Tasks"),
        ("New", "google", "Google Tasks"),
    }


def test_a_refusal_changes_nothing_and_says_why(client, db, owner, remote):
    """Without the permission, and when the service is down, the tasks stay in Janus."""
    denied = client.put("/api/planner/task-backend", json={"backend": "google"})
    assert (denied.status_code, "Allow it first" in denied.json()["detail"]) == (502, True)

    _connect(db, owner, task_backends.REMOTE[GOOGLE].write_scope)
    remote.open_tasks.side_effect = TaskListError("Google Tasks could not be reached.", stops_sync=True)
    down = client.put("/api/planner/task-backend", json={"backend": "google", "move": True})
    assert (down.status_code, down.json()["detail"]) == (502, "Google Tasks could not be reached.")
    assert client.get("/api/planner/task-backends").json()["chosen"] is None


def test_a_task_the_service_does_not_delete_stays(client, db, owner, remote):
    """Deleting it only in Janus would bring it back with the next sync."""
    _connect(db, owner, task_backends.REMOTE[GOOGLE].write_scope)
    client.put("/api/planner/task-backend", json={"backend": "google"})
    task = models.PlannerTask(
        user_id=owner.id, title="Keep", backend=GOOGLE, remote_id="r1", remote_list_id="l1", remote_snapshot={}
    )
    db.add(task)
    db.commit()
    remote.delete.side_effect = TaskListError("Refused.")
    answer = client.delete(f"/api/planner/local/tasks/{task.id}")
    assert (answer.status_code, answer.json()["detail"]) == (502, "Refused.")
    assert [item["title"] for item in client.get("/api/planner/tasks").json()] == ["Keep"]


def test_microsoft_is_asked_for_tasks_only_on_request_and_on_later_sign_ins(db, owner):
    """A registration without the permission keeps working for everyone who does not want it."""
    scope = microsoft_connect_service.TASKS_SCOPE
    app = MagicMock()
    app.initiate_auth_code_flow.return_value = {"state": "s", "auth_uri": "https://login.example/"}

    def asked(**options):
        app.initiate_auth_code_flow.return_value["state"] += "s"
        microsoft_connect_service.begin_login(db, owner.id, "https://janus.example/callback", **options)
        return scope in app.initiate_auth_code_flow.call_args.args[0]

    with patch.object(microsoft_connect_service, "_application", return_value=app):
        assert not asked()
        assert asked(tasks=True)
        oauth_connection_service.upsert_connection(
            db, owner.id, "microsoft", account_email=None, credentials="{}", scopes=[scope]
        )
        assert asked()


def _reminder(db, user, title):
    account = models.EmailAccount(name=title, email=f"{title}@example.org", user_id=user.id)
    db.add(account)
    db.flush()
    mail = models.EmailRecord(account_id=account.id, message_id=title, subject="Bill", sender="City Power")
    db.add(mail)
    db.flush()
    row = models.ReminderMemory(
        title=title,
        kind=models.ReminderKind.EVENT,
        due_at=utcnow() + timedelta(days=2),
        source_email_id=mail.id,
        notes="84.20 EUR",
        dedupe_key=title,
    )
    db.add(row)
    db.commit()
    return row


def test_reminders_show_their_mail_and_can_be_ticked_off_and_back(client, db, owner):
    """Another user's reminder is neither listed nor changed."""
    mine = _reminder(db, owner, "Pay").id
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    foreign = _reminder(db, other, "Theirs").id

    [item] = client.get("/api/planner/reminders").json()
    assert (item["title"], item["notes"], item["source_subject"], item["source_sender"]) == (
        "Pay",
        "84.20 EUR",
        "Bill",
        "City Power",
    )
    assert client.post(f"/api/planner/reminders/{mine}/reopen").status_code == 404
    assert client.post(f"/api/planner/reminders/{mine}/complete").status_code == 204
    assert client.get("/api/planner/reminders").json() == []
    assert client.post(f"/api/planner/reminders/{mine}/complete").status_code == 404
    assert client.post(f"/api/planner/reminders/{mine}/reopen").status_code == 204
    assert len(client.get("/api/planner/reminders").json()) == 1
    assert client.post(f"/api/planner/reminders/{foreign}/complete").status_code == 404
