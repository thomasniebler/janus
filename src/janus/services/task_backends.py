"""Where a user's tasks live: only in Janus, in Google Tasks, or in Microsoft To Do.

The owner picks one backend for all tasks (``users.task_backend``). Every task is a ``PlannerTask``; its ``backend``
says where it lives, and only open tasks of the chosen backend are shown. ``task_sync`` keeps a task and its service
equal; this module knows the backends, what the owner's connections allow, and which tasks are in sight.

Until the owner chose, tasks added in Janus are local and Google Tasks are shown read-only (``TaskRecord``). Jira
issues always are: they belong to a project, not to the owner's list.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import or_
from sqlalchemy.orm import Query, Session

from janus import models
from janus.connectors.google_task_lists import GoogleTaskLists
from janus.connectors.microsoft_todo import MicrosoftTodo
from janus.connectors.task_lists import TaskListClient, TaskListError
from janus.services import google_client, microsoft_connect_service
from janus.services import oauth_connection_service as connections

LOCAL = models.TaskBackend.LOCAL.value
GOOGLE = models.TaskBackend.GOOGLE.value
MICROSOFT = models.TaskBackend.MICROSOFT.value


@dataclass(frozen=True)
class RemoteBackend:
    """A to-do service that can hold the tasks. Its id is also the name of the connection it needs."""

    id: str
    label: str
    provider: models.Provider
    #: The granted scopes without which Janus can neither read nor change the tasks there.
    read_scope: str
    write_scope: str
    is_configured: Callable[[], bool]
    connect: Callable[[Session, models.OAuthConnection, ZoneInfo], TaskListClient]


def _google(db: Session, connection: models.OAuthConnection, zone: ZoneInfo) -> TaskListClient:
    del zone  # Google Tasks gives plain dates
    return GoogleTaskLists(connections.google_credentials(db, connection))


def _microsoft(db: Session, connection: models.OAuthConnection, zone: ZoneInfo) -> TaskListClient:
    token = microsoft_connect_service.access_token(db, connection, [microsoft_connect_service.TASKS_SCOPE])
    return MicrosoftTodo(lambda: token, zone)


REMOTE: dict[str, RemoteBackend] = {
    GOOGLE: RemoteBackend(
        id=GOOGLE,
        label="Google Tasks",
        provider=models.Provider.GOOGLE_TASKS,
        read_scope=google_client.TASKS_SCOPE,
        write_scope=google_client.TASKS_WRITE_SCOPE,
        is_configured=google_client.is_configured,
        connect=_google,
    ),
    MICROSOFT: RemoteBackend(
        id=MICROSOFT,
        label="Microsoft To Do",
        provider=models.Provider.MICROSOFT_TODO,
        read_scope=microsoft_connect_service.TASKS_SCOPE,
        write_scope=microsoft_connect_service.TASKS_SCOPE,
        is_configured=microsoft_connect_service.is_configured,
        connect=_microsoft,
    ),
}


def label(backend: str | None) -> str:
    """The backend's name for the owner."""
    return REMOTE[backend].label if backend in REMOTE else "Janus"


def chosen(db: Session, user_id: int) -> str | None:
    """The backend the owner chose, or ``None``."""
    return db.query(models.User.task_backend).filter(models.User.id == user_id).scalar()


def current(db: Session, user_id: int) -> str:
    """Where a new task goes."""
    return chosen(db, user_id) or LOCAL


def visible_tasks(db: Session, user_id: int) -> Query[models.PlannerTask]:
    """The user's tasks to show: those of the current backend, and finished ones wherever they were."""
    task = models.PlannerTask
    in_sight = or_(task.backend == current(db, user_id), task.status == models.TaskStatus.DONE)
    return db.query(task).filter(task.user_id == user_id, in_sight)


def origin(task: models.PlannerTask) -> dict[str, Any]:
    """Where the task lives and what topic it belongs to, for the owner to see."""
    return {
        "source_label": label(task.backend),
        "backend": task.backend,
        "list_name": task.remote_list_name,
        "external_url": task.remote_url,
        "topic": {"id": task.topic.id, "title": task.topic.title} if task.topic else None,
    }


def unlink(task: models.PlannerTask, backend: str) -> None:
    """Make ``backend`` the task's place, not saved there yet (no commit)."""
    task.backend = backend
    task.remote_id = task.remote_list_id = task.remote_list_name = task.remote_url = None
    task.remote_snapshot = None


def reopen(db: Session, task: models.PlannerTask) -> None:
    """A finished task that is opened again belongs to the current backend (no commit)."""
    task.completed_at = None
    now = current(db, task.user_id)
    if task.backend != now:
        unlink(task, now)


def can_read(connection: models.OAuthConnection | None, backend: RemoteBackend) -> bool:
    """Whether the sign-in lets Janus see the tasks."""
    scopes = (connection.scopes or []) if connection else []
    return backend.read_scope in scopes or backend.write_scope in scopes


def can_write(connection: models.OAuthConnection | None, backend: RemoteBackend) -> bool:
    """Whether the sign-in lets Janus change the tasks."""
    return bool(connection and backend.write_scope in (connection.scopes or []))


def account_of(db: Session, user_id: int, backend: RemoteBackend) -> models.PlannerAccount | None:
    """The planner source that carries the backend's sync state."""
    account = models.PlannerAccount
    return db.query(account).filter(account.user_id == user_id, account.provider == backend.provider).first()


def align_accounts(db: Session, user_id: int) -> None:
    """Sync only the task source the owner chose; before a choice, every one there is (no commit)."""
    choice = chosen(db, user_id)
    if choice is None:
        return
    for backend in REMOTE.values():
        account = account_of(db, user_id, backend)
        if account is None and backend.id == choice:
            db.add(
                models.PlannerAccount(
                    user_id=user_id, name=backend.label, provider=backend.provider, token="", is_active=True
                )
            )
        elif account is not None:
            account.is_active = backend.id == choice
            if not account.is_active:
                account.last_sync_error = None


def client(db: Session, user_id: int, backend: RemoteBackend, zone: ZoneInfo) -> TaskListClient:
    """Sign in to the backend as the owner.

    Raises:
        TaskListError: If it is not connected, or the sign-in expired.
    """
    connection = connections.get_connection(db, user_id, backend.id)
    if connection is None:
        raise TaskListError(f"{backend.label} is not connected. Connect it in Settings.", stops_sync=True)
    try:
        return backend.connect(db, connection, zone)
    except connections.ConnectionUnusableError as exc:
        raise TaskListError(str(exc), stops_sync=True) from exc
