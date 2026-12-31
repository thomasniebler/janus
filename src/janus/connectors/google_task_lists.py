"""Reads and writes the owner's Google Tasks, for ``services/task_sync.py``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error

from janus.connectors import google, google_errors
from janus.connectors.task_lists import RemoteTask, TaskGoneError, TaskListError, readable_title

_PAGE_SIZE = 100
#: Google's name for the list that new tasks go to.
_DEFAULT_LIST = "@default"
#: Retries of a read that Google answers with "too busy"; a write is not repeated, it could count twice.
_READ_RETRIES = 3
_GENERAL_REFUSALS = ("insufficient", "ratelimit", "quota", "accessnotconfigured", "service_disabled")


def _task(raw: dict[str, Any], list_id: str, list_name: str) -> RemoteTask:
    links = raw.get("links") or []
    return RemoteTask(
        id=raw["id"],
        list_id=list_id,
        list_name=list_name,
        title=readable_title(raw.get("title"), raw.get("notes"), *(link.get("description") for link in links)),
        notes=(raw.get("notes") or "").strip() or None,
        done=raw.get("status") == "completed",
        due=date.fromisoformat(raw["due"][:10]) if raw.get("due") else None,
        parent=raw.get("parent"),
        url=raw.get("webViewLink"),
        assigned=bool(raw.get("assignmentInfo")),
    )


def _refuses_everything(error: HttpError) -> bool:
    """Whether a 403 is about the sign-in, the project or a quota, and not about this one task."""
    found = google_errors.reasons(error).lower()
    return not found.strip() or any(word in found for word in _GENERAL_REFUSALS)


def _body(changes: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {}
    if "title" in changes:
        body["title"] = changes["title"]
    if "notes" in changes:
        body["notes"] = changes["notes"] or ""
    if "done" in changes:
        body["status"] = "completed" if changes["done"] else "needsAction"
        if not changes["done"]:
            body["completed"] = None
    if "due" in changes:
        body["due"] = f"{changes['due'].isoformat()}T00:00:00.000Z" if changes["due"] else None
    return body


class GoogleTaskLists:
    """One owner's Google Tasks."""

    has_subtasks = True

    def __init__(self, credentials: Credentials) -> None:
        """Bind the signed-in owner."""
        self._service = google.build_service("tasks", "v1", credentials)
        self._names: dict[str, str] = {}

    @staticmethod
    def _run(request: Any, *, retries: int = 0) -> Any:
        try:
            return request.execute(num_retries=retries)
        except HttpError as exc:
            status = int(exc.resp.status)
            if status in {404, 410}:
                raise TaskGoneError("Google Tasks no longer has this task.") from exc
            stops = status in {401, 429} or status >= 500 or (status == 403 and _refuses_everything(exc))
            raise TaskListError(google_errors.explain(exc), stops_sync=stops) from exc
        except (GoogleAuthError, HttpLib2Error, OSError) as exc:
            raise TaskListError("Google Tasks could not be reached.", stops_sync=True) from exc

    def _pages(self, method: Callable[..., Any], **params: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        token: str | None = None
        while True:
            page = self._run(method(**params, **({"pageToken": token} if token else {})), retries=_READ_RETRIES)
            items.extend(page.get("items", []))
            token = page.get("nextPageToken")
            if not token:
                return items

    def _load_names(self) -> dict[str, str]:
        if not self._names:
            lists = self._pages(self._service.tasklists().list, maxResults=_PAGE_SIZE)
            self._names = {entry["id"]: entry.get("title") or "Google Tasks" for entry in lists}
        return self._names

    def open_tasks(self) -> list[RemoteTask]:
        """Every open task of every list, also those assigned to the owner in Docs or Chat."""
        found: list[RemoteTask] = []
        for list_id, name in self._load_names().items():
            raw = self._pages(
                self._service.tasks().list,
                tasklist=list_id,
                maxResults=_PAGE_SIZE,
                showCompleted=False,
                showDeleted=False,
                showHidden=False,
                showAssigned=True,
            )
            found.extend(_task(item, list_id, name) for item in raw)
        return [task for task in found if not task.done]

    def get(self, list_id: str, task_id: str) -> RemoteTask | None:
        """One task, also a completed one; ``None`` when it was deleted."""
        try:
            raw = self._run(self._service.tasks().get(tasklist=list_id, task=task_id), retries=_READ_RETRIES)
        except TaskGoneError:
            return None
        return None if raw.get("deleted") else _task(raw, list_id, self._load_names().get(list_id, "Google Tasks"))

    def create(self, changes: dict[str, Any]) -> RemoteTask:
        """Add a task: below its parent in the parent's list, else to the default list."""
        list_id = changes.get("list_id") or _DEFAULT_LIST
        parent = {"parent": changes["parent"]} if changes.get("parent") else {}
        raw = self._run(self._service.tasks().insert(tasklist=list_id, body=_body(changes), **parent))
        if list_id == _DEFAULT_LIST:
            default = self._run(self._service.tasklists().get(tasklist=_DEFAULT_LIST), retries=_READ_RETRIES)
            list_id, name = default["id"], default.get("title") or "Google Tasks"
        else:
            name = self._load_names().get(list_id, "Google Tasks")
        return _task(raw, list_id, name)

    def update(self, list_id: str, task_id: str, changes: dict[str, Any]) -> None:
        """Change only the given fields."""
        body = _body(changes)
        if body:
            self._run(self._service.tasks().patch(tasklist=list_id, task=task_id, body=body))
        if "parent" in changes:
            parent = {"parent": changes["parent"]} if changes["parent"] else {}
            self._run(self._service.tasks().move(tasklist=list_id, task=task_id, **parent))

    def delete(self, list_id: str, task_id: str) -> None:
        """Delete a task; one that is already gone is fine.

        Raises:
            TaskListError: If it was assigned to the owner: Google would delete it in the document or chat as well.
        """
        task = self.get(list_id, task_id)
        if task is None:
            return
        if task.assigned:
            raise TaskListError(
                "This task was assigned to you in Google Docs or Chat. Tick it off, or remove it there."
            )
        try:
            self._run(self._service.tasks().delete(tasklist=list_id, task=task_id))
        except TaskGoneError:
            return

    def close(self) -> None:
        """Release connections."""
        self._service.close()
