"""Choosing where the user's tasks live, and moving the open ones there.

A move changes the rows at once; ``task_sync`` then saves them at the new service and, when asked, deletes the
originals at the old one, each only after its copy is safe. Whatever stays behind is out of sight, not lost.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from janus import models
from janus.coaches import setup as coach_setup
from janus.connectors.task_lists import TaskListError
from janus.schemas import planner as planner_schemas
from janus.services import oauth_connection_service as connections
from janus.services import planner_item_deletion, task_backends, task_sending, task_sync
from janus.services.task_backends import LOCAL, REMOTE, RemoteBackend
from janus.time_utils import utcnow


def _open_tasks(db: Session, user_id: int) -> list[models.PlannerTask]:
    task = models.PlannerTask
    return db.query(task).filter(task.user_id == user_id, task.status != models.TaskStatus.DONE).order_by(task.id).all()


def _read_only_count(db: Session, user_id: int, backend: RemoteBackend) -> int:
    """Open tasks that are only shown so far, before the owner's first choice."""
    record, account = models.TaskRecord, models.PlannerAccount
    return (
        db.query(func.count(record.id))
        .join(account, account.id == record.planner_account_id)
        .filter(
            account.user_id == user_id,
            account.provider == backend.provider,
            record.status != models.TaskStatus.DONE,
        )
        .scalar()
        or 0
    )


def overview(db: Session, user_id: int) -> planner_schemas.TaskBackends:
    """The places the owner can choose from, how many open tasks each holds, and what is still being sent."""
    counts: defaultdict[str, int] = defaultdict(int)
    for task in _open_tasks(db, user_id):
        counts[task.backend] += 1
    options = [
        planner_schemas.TaskBackendOption(
            id=LOCAL, label=task_backends.label(LOCAL), access="write", open_tasks=counts[LOCAL]
        )
    ]
    source = None
    current = task_backends.current(db, user_id)
    for backend in REMOTE.values():
        connection = connections.get_connection(db, user_id, backend.id)
        if connection is None and not backend.is_configured():
            continue
        can_write = task_backends.can_write(connection, backend)
        options.append(
            planner_schemas.TaskBackendOption(
                id=backend.id,
                label=backend.label,
                access="write" if can_write else "read" if connection else "none",
                account=connection.account_email if connection else None,
                open_tasks=counts[backend.id] + _read_only_count(db, user_id, backend),
            )
        )
        if backend.id == current:
            source = task_backends.account_of(db, user_id, backend)
    return planner_schemas.TaskBackends(
        chosen=task_backends.chosen(db, user_id),
        options=options,
        unsent=task_sync.unsent_count(db, user_id),
        error=source.last_sync_error if source else None,
        last_sync_at=source.last_sync_at if source else None,
    )


def _fetch_others(db: Session, user_id: int, target: str) -> None:
    """Bring the tasks of the other services up to date before they are moved."""
    for backend in REMOTE.values():
        connection = connections.get_connection(db, user_id, backend.id)
        if backend.id == target or not task_backends.can_read(connection, backend):
            continue
        is_known = any(task.backend == backend.id for task in _open_tasks(db, user_id))
        if not is_known and not _read_only_count(db, user_id, backend):
            continue
        try:
            task_sync.pull(db, user_id, backend)
        except TaskListError:
            db.rollback()
            if not is_known:  # nothing to move but what the service has
                raise


def _family(task: models.PlannerTask) -> set[int]:
    """The task and everything above it."""
    ids: set[int] = set()
    above: models.PlannerTask | None = task
    while above is not None and above.id not in ids:
        ids.add(above.id)
        above = above.parent
    return ids


class _Twins:
    """The tasks already at the new place, to find the one that is equal to a task that moves there."""

    def __init__(self, db: Session, user_id: int, there: list[models.PlannerTask]) -> None:
        self.there = there
        self.zone = ZoneInfo(coach_setup.owner_timezone(db, user_id))
        thread = models.Conversation
        rows = db.query(thread.planner_task_id).filter(thread.user_id == user_id, thread.planner_task_id.is_not(None))
        self.with_thread = {task_id for (task_id,) in rows}

    def _facts(self, task: models.PlannerTask) -> tuple[str, object, str | None]:
        day = task.due_at.replace(tzinfo=UTC).astimezone(self.zone).date() if task.due_at else None
        return task.title, day, task.description

    def take(self, task: models.PlannerTask) -> models.PlannerTask | None:
        """The equal task, once; never one that cannot be joined without losing something."""
        for twin in self.there:
            if not task_sync.is_same(self._facts(task), self._facts(twin)):
                continue
            both_have_threads = {task.id, twin.id} <= self.with_thread
            both_have_originals = task.moved_from is not None and twin.moved_from is not None
            is_related = twin.id in _family(task) or task.id in _family(twin)
            if not (both_have_threads or both_have_originals or is_related):
                self.there.remove(twin)
                return twin
        return None


def _join(db: Session, twin: models.PlannerTask, task: models.PlannerTask) -> None:
    """Give ``task`` everything its equal ``twin`` has, which is deleted afterwards (no commit)."""
    for name in ("remote_id", "remote_list_id", "remote_list_name", "remote_url", "remote_snapshot"):
        setattr(task, name, getattr(twin, name))
    for name in ("description", "parent_task_id", "priority", "scheduled_for", "sort_order", "moved_from", "topic_id"):
        if getattr(task, name) in (None, ""):
            setattr(task, name, getattr(twin, name))
    if task.urgency == models.TaskUrgency.NORMAL:
        task.urgency = twin.urgency
    db.flush()
    for column in (
        models.PlannerTask.parent_task_id,
        models.PlannerLink.planner_task_id,
        models.PlannerSuggestion.target_task_id,
        models.Conversation.planner_task_id,
    ):
        db.query(column.class_).filter(column.class_.user_id == task.user_id, column == twin.id).update(
            {column: task.id}, synchronize_session=False
        )
    db.expire_all()  # the next twin may be a subtask that just got a new parent


def _move(db: Session, user_id: int, target: str, *, delete_originals: bool) -> None:
    """Make every open task one of ``target``; an equal one that is there already becomes the same task."""
    tasks = _open_tasks(db, user_id)
    there = _Twins(db, user_id, [task for task in tasks if task.backend == target])
    twins: list[int] = []
    for task in tasks:
        if task.backend == target:
            continue
        origin = {"backend": task.backend, "list_id": task.remote_list_id, "id": task.remote_id}
        has_original = delete_originals and task.remote_id is not None
        task_backends.unlink(task, target)
        if has_original:
            task.moved_from = origin
        twin = there.take(task)
        if twin is not None:
            _join(db, twin, task)
            twins.append(twin.id)
    db.commit()
    for twin_id in twins:
        planner_item_deletion.delete_local_task(db, user_id, twin_id)


def _drop_read_only(db: Session, user_id: int) -> None:
    accounts = [task_backends.account_of(db, user_id, backend) for backend in REMOTE.values()]
    ids = [account.id for account in accounts if account is not None]
    db.query(models.TaskRecord).filter(models.TaskRecord.planner_account_id.in_(ids)).delete(synchronize_session=False)


def choose(db: Session, user_id: int, target: str, *, move: bool, delete_originals: bool) -> None:
    """Make ``target`` the place of all tasks, and move the open ones there if asked.

    The service is asked first, so nothing changes when it cannot be reached.

    Raises:
        TaskListError: If ``target`` is not connected, may not be changed by Janus, or does not answer.
    """
    backend = REMOTE.get(target)
    if backend is not None:
        connection = connections.get_connection(db, user_id, target)
        if not task_backends.can_write(connection, backend):
            raise TaskListError(f"Janus may not change your tasks in {backend.label} yet. Allow it first.")
    with task_sync.syncing(db, user_id):
        if backend is not None:
            task_sync.pull(db, user_id, backend)
        if move:
            _fetch_others(db, user_id, target)
            _move(db, user_id, target, delete_originals=delete_originals)
        user = db.get(models.User, user_id)
        user.task_backend = target
        _drop_read_only(db, user_id)
        db.flush()
        task_backends.align_accounts(db, user_id)
        db.flush()
        source = task_backends.account_of(db, user_id, backend) if backend else None
        if source is not None:  # its tasks were fetched just now
            source.last_sync_at, source.last_sync_error = utcnow(), None
        db.commit()
    task_sending.request_send(user_id)
