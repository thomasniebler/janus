"""Reads and writes the owner's Microsoft To Do through Graph, for ``services/task_sync.py``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from janus.connectors.microsoft_graph import GraphError, MicrosoftGraphClient, _path_segment, html_to_text
from janus.connectors.task_lists import RemoteTask, TaskGoneError, TaskListError, readable_title

_PAGES = 100
#: The list of flagged mails: its entries are mails, which Janus shows elsewhere.
_SKIPPED_LISTS = frozenset({"flaggedEmails"})


def _due_date(value: dict[str, Any] | None, zone: ZoneInfo) -> date | None:
    """The day a task is due. Graph gives a midnight, which in UTC can lie on the evening before."""
    raw = (value or {}).get("dateTime")
    if not raw:
        return None
    moment = datetime.fromisoformat(raw[:19])
    if moment.time() == time(0) or (value or {}).get("timeZone") not in {"UTC", "Etc/UTC", None}:
        return moment.date()
    return moment.replace(tzinfo=UTC).astimezone(zone).date()


def _notes(body: dict[str, Any] | None) -> str | None:
    content = (body or {}).get("content") or ""
    if ((body or {}).get("contentType") or "").lower() == "html":
        content = html_to_text(content)
    return content.strip() or None


class MicrosoftTodo:
    """One owner's Microsoft To Do. Its steps inside a task are no tasks and stay there."""

    has_subtasks = False

    def __init__(
        self, token_provider: Callable[[], str], zone: ZoneInfo, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        """Bind the signed-in owner and the time zone their days are in."""
        self._graph = MicrosoftGraphClient(token_provider, transport=transport)
        self._zone = zone
        self._lists: dict[str, str] = {}
        self._default: str | None = None

    def _call(self, call: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        try:
            return call(*args, **kwargs)
        except GraphError as exc:
            if exc.status_code in {404, 410}:
                raise TaskGoneError("Microsoft To Do no longer has this task.") from exc
            if exc.status_code in {401, 403}:
                message = "Microsoft does not let Janus change your tasks. Allow it under Settings → Connections."
                raise TaskListError(message, stops_sync=True) from exc
            stops = exc.status_code in {0, 429} or exc.status_code >= 500
            message = "Microsoft To Do could not be reached." if stops else "Microsoft To Do refused the change."
            raise TaskListError(message, stops_sync=stops) from exc

    def _load_lists(self) -> dict[str, str]:
        if not self._lists:
            for entry in self._call(self._graph._paged, "/me/todo/lists", {"$top": 100}):
                if entry.get("wellknownListName") in _SKIPPED_LISTS:
                    continue
                self._lists[entry["id"]] = entry.get("displayName") or "Microsoft To Do"
                if entry.get("wellknownListName") == "defaultList":
                    self._default = entry["id"]
        return self._lists

    def _task(self, raw: dict[str, Any], list_id: str) -> RemoteTask:
        notes = _notes(raw.get("body"))
        return RemoteTask(
            id=raw["id"],
            list_id=list_id,
            list_name=self._load_lists().get(list_id, "Microsoft To Do"),
            title=readable_title(raw.get("title"), notes),
            notes=notes,
            done=raw.get("status") == "completed",
            due=_due_date(raw.get("dueDateTime"), self._zone),
        )

    def _body(self, changes: dict[str, Any]) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if "title" in changes:
            body["title"] = changes["title"]
        if "notes" in changes:
            body["body"] = {"content": changes["notes"] or "", "contentType": "text"}
        if "done" in changes:
            body["status"] = "completed" if changes["done"] else "notStarted"
        if "due" in changes:
            due = changes["due"]
            body["dueDateTime"] = (
                {"dateTime": f"{due.isoformat()}T00:00:00", "timeZone": self._zone.key} if due else None
            )
        return body

    @staticmethod
    def _path(list_id: str, task_id: str | None = None) -> str:
        path = f"/me/todo/lists/{_path_segment(list_id)}/tasks"
        return f"{path}/{_path_segment(task_id)}" if task_id else path

    def open_tasks(self) -> list[RemoteTask]:
        """Every open task of every list."""
        found: list[RemoteTask] = []
        for list_id in self._load_lists():
            raw = self._call(
                self._graph._paged,
                self._path(list_id),
                {"$filter": "status ne 'completed'", "$top": 100},
                max_pages=_PAGES,
            )
            found.extend(self._task(item, list_id) for item in raw)
        return [task for task in found if not task.done]

    def get(self, list_id: str, task_id: str) -> RemoteTask | None:
        """One task, also a completed one; ``None`` when it was deleted."""
        try:
            raw = self._call(self._graph._request, "GET", self._path(list_id, task_id))
        except TaskGoneError:
            return None
        return self._task(raw, list_id)

    def create(self, changes: dict[str, Any]) -> RemoteTask:
        """Add a task to the owner's default list."""
        self._load_lists()
        if self._default is None:
            raise TaskListError("Microsoft To Do has no default list.", stops_sync=True)
        raw = self._call(self._graph._request, "POST", self._path(self._default), json=self._body(changes))
        return self._task(raw, self._default)

    def update(self, list_id: str, task_id: str, changes: dict[str, Any]) -> None:
        """Change only the given fields."""
        body = self._body(changes)
        if body:
            self._call(self._graph._request, "PATCH", self._path(list_id, task_id), json=body)

    def delete(self, list_id: str, task_id: str) -> None:
        """Delete a task; one that is already gone is fine."""
        try:
            self._call(self._graph._request, "DELETE", self._path(list_id, task_id))
        except TaskGoneError:
            return

    def close(self) -> None:
        """Release connections."""
        self._graph.close()
