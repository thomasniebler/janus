"""What Janus needs from an outside to-do service, and the shape its tasks come in.

A leaf module like the other connectors: ``google_task_lists`` and ``microsoft_todo`` implement
:class:`TaskListClient`; ``services/task_sync.py`` is the only caller and knows nothing about either API.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

UNTITLED = "Untitled task"
#: The longest title that Google Tasks takes, and a length To Do takes too.
TITLE_LIMIT = 1024
#: The longest notes that Google Tasks takes.
NOTES_LIMIT = 8192


class TaskListError(RuntimeError):
    """The service refused or could not be reached; the message is safe to show the owner.

    ``stops_sync`` marks what would refuse the next task too: no permission, no answer, too many requests.
    """

    def __init__(self, message: str, *, stops_sync: bool = False) -> None:
        """Keep whether going on with the next task makes sense."""
        super().__init__(message)
        self.stops_sync = stops_sync


class TaskGoneError(TaskListError):
    """The service no longer has the task."""


@dataclass(frozen=True)
class RemoteTask:
    """One task as the service has it now."""

    id: str
    list_id: str
    list_name: str
    title: str
    notes: str | None
    done: bool
    #: A calendar day: neither service gives other apps the time of day.
    due: date | None
    #: The task above it, where the service has subtasks.
    parent: str | None = None
    #: The task's own page at the service.
    url: str | None = None
    #: Came from a document or chat of the service, where deleting the task deletes the original too.
    assigned: bool = False


class TaskListClient(Protocol):
    """A to-do service, signed in as one owner. ``changes`` has keys of :class:`RemoteTask`."""

    #: The service has subtasks that are tasks themselves.
    has_subtasks: bool

    def open_tasks(self) -> list[RemoteTask]:
        """Every open task of every list."""
        ...

    def get(self, list_id: str, task_id: str) -> RemoteTask | None:
        """One task, also a completed one; ``None`` when it was deleted."""
        ...

    def create(self, changes: dict[str, Any]) -> RemoteTask:
        """Add a task to the owner's default list."""
        ...

    def update(self, list_id: str, task_id: str, changes: dict[str, Any]) -> None:
        """Change only the given fields."""
        ...

    def delete(self, list_id: str, task_id: str) -> None:
        """Delete a task; one that is already gone is fine."""
        ...

    def close(self) -> None:
        """Release connections."""
        ...


def readable_title(title: str | None, *fallbacks: str | None) -> str:
    """The title, or the first line of something else that says what a task without a title is about."""
    for text in (title, *fallbacks):
        lines = (text or "").strip().splitlines()
        if lines and lines[0].strip():
            return lines[0].strip()[:TITLE_LIMIT]
    return UNTITLED
