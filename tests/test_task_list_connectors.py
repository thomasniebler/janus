"""What Janus sends to Google Tasks and Microsoft To Do, and how it reads their answers."""

import json
from datetime import date
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from janus.connectors import google
from janus.connectors.google_task_lists import GoogleTaskLists
from janus.connectors.microsoft_todo import MicrosoftTodo
from janus.connectors.task_lists import UNTITLED, TaskGoneError, TaskListError

BERLIN = ZoneInfo("Europe/Berlin")


@pytest.fixture
def google_tasks(monkeypatch):
    """Google Tasks answering with a list of ``(status, body)``; ``sent`` holds the requests."""

    def make(*answers):
        http = HttpMockSequence([({"status": str(status)}, json.dumps(body)) for status, body in answers])
        monkeypatch.setattr(google, "build_service", lambda *args: build("tasks", "v1", http=http))
        return SimpleNamespace(client=GoogleTaskLists(None), http=http)

    return make


def _sent(http):
    return [
        (method, uri.split("/tasks/v1/")[1], json.loads(body) if body else None)
        for uri, method, body, _ in http.request_sequence
    ]


def test_google_lists_open_tasks_of_every_list_with_readable_titles(google_tasks):
    """Google lists open tasks of every list with readable titles."""
    fake = google_tasks(
        (200, {"items": [{"id": "a", "title": "Private"}, {"id": "b", "title": "Shopping"}]}),
        (
            200,
            {
                "items": [{"id": "1", "title": "", "notes": "Ask Kim\nabout it", "status": "needsAction"}],
                "nextPageToken": "p2",
            },
        ),
        (
            200,
            {
                "items": [
                    {
                        "id": "2",
                        "title": " ",
                        "status": "needsAction",
                        "due": "2027-01-02T00:00:00.000Z",
                        "parent": "1",
                        "assignmentInfo": {"surfaceType": "DOCUMENT"},
                    }
                ]
            },
        ),
        (200, {"items": [{"id": "3", "title": "Milk", "status": "completed"}]}),
    )
    first, second = fake.client.open_tasks()
    # Google leaves out what was assigned in a document or a chat unless it is asked for.
    assert all("showAssigned=true" in path for _, path, _ in _sent(fake.http)[1:])
    assert (first.title, first.notes, first.list_name) == ("Ask Kim", "Ask Kim\nabout it", "Private")
    assert (second.title, second.due, second.parent, second.assigned) == (UNTITLED, date(2027, 1, 2), "1", True)


def test_google_changes_only_the_given_fields(google_tasks):
    """Google changes only the given fields."""
    fake = google_tasks((200, {}), (200, {}), (200, {}))
    fake.client.update("a", "1", {"done": True})
    fake.client.update("a", "1", {"done": False, "due": None})
    fake.client.update("a", "1", {"parent": "9"})
    assert _sent(fake.http) == [
        ("PATCH", "lists/a/tasks/1?alt=json", {"status": "completed"}),
        ("PATCH", "lists/a/tasks/1?alt=json", {"status": "needsAction", "completed": None, "due": None}),
        ("POST", "lists/a/tasks/1/move?parent=9&alt=json", None),
    ]


def test_google_adds_to_the_default_list(google_tasks):
    """Google adds to the default list."""
    fake = google_tasks((200, {"id": "7", "title": "New"}), (200, {"id": "a", "title": "Private"}))
    task = fake.client.create({"title": "New", "due": date(2027, 1, 2)})
    assert (task.id, task.list_id, task.list_name) == ("7", "a", "Private")
    assert _sent(fake.http)[0] == (
        "POST",
        "lists/%40default/tasks?alt=json",
        {"title": "New", "due": "2027-01-02T00:00:00.000Z"},
    )


def _google_error(reason):
    return {"error": {"errors": [{"reason": reason}]}}


@pytest.mark.parametrize(
    ("status", "reason", "stops"),
    [
        (401, "authError", True),
        (403, "insufficientPermissions", True),
        (403, "forbidden", False),
        (400, "invalid", False),
    ],
)
def test_google_refusals_of_one_task_do_not_stop_the_sync(google_tasks, status, reason, stops):
    """Google refusals of one task do not stop the sync."""
    fake = google_tasks((status, _google_error(reason)))
    with pytest.raises(TaskListError) as error:
        fake.client.update("a", "1", {"title": "x"})
    assert error.value.stops_sync is stops


def test_google_knows_a_task_that_is_gone(google_tasks):
    """Google knows a task that is gone."""
    fake = google_tasks((404, {}), (404, {}), (404, {}), (200, {"id": "1", "deleted": True}))
    assert fake.client.get("a", "1") is None
    fake.client.delete("a", "1")
    with pytest.raises(TaskGoneError):
        fake.client.update("a", "1", {"title": "x"})
    assert fake.client.get("a", "1") is None


def test_google_never_deletes_an_assigned_task(google_tasks):
    """Deleting it would delete it in the document or chat it comes from, too."""
    fake = google_tasks((200, {"id": "1", "assignmentInfo": {"surfaceType": "DOCUMENT"}}))
    fake.client._names = {"a": "Private"}
    with pytest.raises(TaskListError, match="assigned to you"):
        fake.client.delete("a", "1")
    assert [method for method, _, _ in _sent(fake.http)] == ["GET"]


LISTS = {
    "value": [
        {"id": "main", "displayName": "Tasks", "wellknownListName": "defaultList"},
        {"id": "flags", "displayName": "Flagged Emails", "wellknownListName": "flaggedEmails"},
    ]
}


@pytest.fixture
def todo():
    """Microsoft To Do answering by path; ``sent`` holds the writes."""
    answers, sent = {"/v1.0/me/todo/lists": (200, LISTS)}, []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            sent.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        status, body = answers.get(request.url.path, (404, {"error": {"code": "ErrorItemNotFound"}}))
        return httpx.Response(status, json=body)

    client = MicrosoftTodo(lambda: "token", BERLIN, transport=httpx.MockTransport(handle))
    return SimpleNamespace(client=client, answers=answers, sent=sent)


@pytest.mark.parametrize(
    ("moment", "zone"),
    [
        ("2027-01-02T00:00:00.0000000", "UTC"),
        ("2027-01-01T23:00:00.0000000", "UTC"),  # midnight in Berlin
        ("2027-01-02T00:00:00.0000000", "Europe/Berlin"),
    ],
)
def test_to_do_dates_are_the_owners_days(todo, moment, zone):
    """To Do dates are the owners days."""
    todo.answers["/v1.0/me/todo/lists/main/tasks"] = (
        200,
        {
            "value": [
                {
                    "id": "1",
                    "title": "Tax",
                    "status": "inProgress",
                    "body": {"content": "<p>Form</p>", "contentType": "html"},
                    "dueDateTime": {"dateTime": moment, "timeZone": zone},
                }
            ]
        },
    )
    [task] = todo.client.open_tasks()
    assert (task.title, task.notes, task.done, task.due) == ("Tax", "Form", False, date(2027, 1, 2))
    assert task.list_name == "Tasks"


def test_to_do_writes(todo):
    """To Do writes."""
    path = "/v1.0/me/todo/lists/main/tasks"
    todo.answers[path] = (201, {"id": "1", "title": "Tax"})
    todo.answers[f"{path}/1"] = (200, {"id": "1", "title": "Tax"})
    assert todo.client.create({"title": "Tax", "due": date(2027, 1, 2)}).list_id == "main"
    todo.client.update("main", "1", {"done": True, "notes": None, "due": None})
    todo.client.delete("main", "2")
    assert todo.client.get("main", "2") is None
    due = {"dateTime": "2027-01-02T00:00:00", "timeZone": "Europe/Berlin"}
    assert todo.sent == [
        ("POST", path, {"title": "Tax", "dueDateTime": due}),
        (
            "PATCH",
            f"{path}/1",
            {"status": "completed", "body": {"content": "", "contentType": "text"}, "dueDateTime": None},
        ),
        ("DELETE", f"{path}/2", None),
    ]


@pytest.mark.parametrize(("status", "stops"), [(403, True), (503, True), (400, False)])
def test_to_do_refusals(todo, status, stops):
    """To Do refusals."""
    todo.answers["/v1.0/me/todo/lists/main/tasks/1"] = (status, {})
    with pytest.raises(TaskListError) as error:
        todo.client.update("main", "1", {"title": "x"})
    assert error.value.stops_sync is stops
