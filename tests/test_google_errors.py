"""Google API errors reach the owner as a short message, and one failing source leaves the others alone."""

import json

import httplib2
import pytest
from googleapiclient.errors import HttpError

from janus import models, planner_service
from janus.connectors import google_errors


def _error(status: int, body: object) -> HttpError:
    content = body if isinstance(body, bytes) else json.dumps(body).encode()
    return HttpError(httplib2.Response({"status": status}), content, uri="https://tasks.googleapis.com/tasks/v1/x")


def _disabled(service: str, project: str = "123456789012") -> HttpError:
    """What Google answers while ``service`` is off in the project."""
    message = (
        "Google Tasks API has not been used in project 1 before or it is disabled. Enable it by visiting "
        f"https://console.developers.google.com/apis/api/{service}/overview?project={project} then retry."
    )
    reason = {"message": message, "domain": "usageLimits", "reason": "accessNotConfigured"}
    return _error(403, {"error": {"code": 403, "message": message, "errors": [reason]}})


@pytest.mark.parametrize(
    ("service", "name"),
    [
        ("tasks.googleapis.com", "Google Tasks API"),
        ("calendar-json.googleapis.com", "Google Calendar API"),
        ("drive.googleapis.com", "Google Drive API"),
        ("sheets.googleapis.com", "Google Sheets API"),
    ],
)
def test_a_disabled_api_is_named_with_its_enable_page(service, name):
    """The message says which API is off and ends with the page that switches it on."""
    message = google_errors.explain(_disabled(service))
    assert message.startswith(f"The {name} is not enabled")
    assert message.endswith(f": https://console.cloud.google.com/apis/api/{service}/overview?project=123456789012")
    assert "HttpError" not in message
    assert len(message) <= models.Coach.sync_error.type.length, "a coach would store it cut off"


@pytest.mark.parametrize(
    "error",
    [
        _error(403, {"error": {"details": [{"reason": "SERVICE_DISABLED"}]}}),
        _disabled("unknown.googleapis.com"),
    ],
)
def test_an_api_google_does_not_name_gets_the_api_library(error):
    """Without a known service in the answer, the link goes to the list of all APIs."""
    assert google_errors.explain(error).endswith(": https://console.cloud.google.com/apis/library")


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (_error(401, {}), "Connect Google again"),
        (_error(403, {"error": {"errors": [{"reason": "insufficientPermissions"}]}}), "Connect Google again"),
        (_error(403, {"error": {"errors": [{"reason": "userRateLimitExceeded"}]}}), "busy"),
        (_error(503, b"not json"), "busy"),
        (_error(400, b"not json"), "Google refused the request (400)."),
        (RuntimeError("Microsoft is not connected."), "Microsoft is not connected."),
    ],
)
def test_other_errors_are_short_too(error, message):
    """No Google error is shown raw; other errors keep their text."""
    assert message in google_errors.explain(error)


def test_a_disabled_api_does_not_stop_the_other_sources(db, monkeypatch):
    """Regression: the raw HttpError was shown; the sources before and after the failing one still sync."""
    user = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(user)
    db.commit()
    sources = {
        "Calendar": models.Provider.GOOGLE_CALENDAR,
        "Tasks": models.Provider.GOOGLE_TASKS,
        "Jira": models.Provider.JIRA,
    }
    for name, provider in sources.items():
        db.add(models.PlannerAccount(name=name, provider=provider, user_id=user.id, token="x"))
        db.commit()

    class Connector:
        def __init__(self, name):
            self.name = name

        def fetch_tasks(self):
            if self.name == "Tasks":
                raise _disabled("tasks.googleapis.com")
            return [{"external_id": "1", "title": self.name, "status": models.TaskStatus.TODO, "due_date": None}]

        def fetch_events(self, start, end):
            return []

    logged: list[str] = []
    monkeypatch.setattr(planner_service.event_logger, "log", lambda _type, _source, message, *_: logged.append(message))
    monkeypatch.setattr(planner_service.PlannerService, "get_connector", lambda self, account: Connector(account.name))
    planner_service.PlannerService(db).sync_all()
    db.expire_all()

    accounts = {account.name: account for account in db.query(models.PlannerAccount).all()}
    assert accounts["Tasks"].last_sync_error.startswith("The Google Tasks API is not enabled")
    assert accounts["Tasks"].last_sync_at is None
    for name in ("Calendar", "Jira"):
        assert accounts[name].last_sync_error is None and accounts[name].last_sync_at is not None
    assert {task.title for task in db.query(models.TaskRecord).all()} == {"Calendar", "Jira"}
    failures = [message for message in logged if message.startswith("Failed to sync")]
    assert len(failures) == 1 and "HttpError" not in failures[0]
