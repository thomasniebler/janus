"""Keeps the user's tasks equal with the to-do service they chose, in both directions.

A task remembers what both sides last agreed on (``remote_snapshot``). A field that differs from it in Janus still
has to be sent; a field that differs at the service is taken over, unless it was changed in Janus too: then Janus
wins. So nothing has to announce a change, a failed one is sent with the next sync, and no write waits for Google.

:func:`install` sends changes right after they are saved. ``PlannerService`` runs :func:`sync` every 30 minutes.
Urgency, order, time of day and deeper levels of subtasks stay in Janus: the services cannot hold them.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from janus import database, models, planner_trigger_events
from janus.connectors.task_lists import (
    NOTES_LIMIT,
    TITLE_LIMIT,
    RemoteTask,
    TaskGoneError,
    TaskListClient,
    TaskListError,
)
from janus.planner_trigger_events import PendingPlannerEvent
from janus.services import coach_setup, planner_item_deletion, task_backends, thread_todos
from janus.services.task_backends import RemoteBackend
from janus.time_utils import utcnow
from janus.trigger_events import TriggerEvent

logger = logging.getLogger(__name__)

_FIELDS = ("title", "notes", "done", "due", "parent")
#: Stands for a due date in the snapshot that Janus changed since.
_CHANGED_DUE = "changed"
_SYNCING = "janus_task_sync"
_CHANGED = "janus_task_sync_users"

_locks: defaultdict[int, threading.RLock] = defaultdict(threading.RLock)


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def _notes(text: str | None) -> str | None:
    return (text or "")[:NOTES_LIMIT].strip() or None


def is_same(ours: tuple[str, object, str | None], theirs: tuple[str, object, str | None]) -> bool:
    """Whether two tasks, each as title, the owner's day it is due and notes, can become one without losing notes."""
    titles = [" ".join(title.casefold().split()) for title in (ours[0], theirs[0])]
    notes = {_notes(ours[2]), _notes(theirs[2])} - {None}
    return titles[0] == titles[1] and ours[1] == theirs[1] and len(notes) < 2


@contextmanager
def syncing(db: Session, user_id: int) -> Iterator[None]:
    """One sync per user at a time, whose own writes do not start another one."""
    with _locks[user_id]:
        outer = db.info.get(_SYNCING, False)
        db.info[_SYNCING] = True
        try:
            yield
        finally:
            db.info[_SYNCING] = outer


class _Side:
    """The tasks of one user at one service, and their rows in Janus."""

    def __init__(self, db: Session, user_id: int, backend: RemoteBackend, client: TaskListClient, zone: ZoneInfo):
        self.db = db
        self.user_id = user_id
        self.backend = backend
        self.client = client
        self.zone = zone

    def rows(self) -> list[models.PlannerTask]:
        task = models.PlannerTask
        return self.db.query(task).filter(task.user_id == self.user_id, task.backend == self.backend.id).all()

    def day(self, moment: datetime | None) -> str | None:
        """The owner's calendar day of a stored (naive UTC) time."""
        return _iso(moment.replace(tzinfo=UTC).astimezone(self.zone).date()) if moment else None

    def _parent(self, task: models.PlannerTask) -> str | None:
        """The task above at the service, which has one level of subtasks only, within a list."""
        above = task.parent
        if not self.client.has_subtasks or above is None or above.backend != self.backend.id or not above.remote_id:
            return None
        if (above.remote_snapshot or {}).get("parent"):
            return None
        return above.remote_id if task.remote_list_id in {None, above.remote_list_id} else None

    def mirror(self, task: models.PlannerTask) -> dict[str, Any]:
        """The task as the service would hold it."""
        agreed = task.remote_snapshot or {}
        # An untouched date keeps its day, also when the owner's time zone changed since.
        unmoved = "due" in agreed and agreed.get("due_at") == _iso(task.due_at)
        return {
            "title": task.title[:TITLE_LIMIT],
            "notes": _notes(task.description),
            "done": task.status == models.TaskStatus.DONE,
            "due": agreed["due"] if unmoved else self.day(task.due_at),
            "parent": self._parent(task),
        }

    def unsent(self, task: models.PlannerTask) -> dict[str, Any]:
        """What the service does not know yet; empty when both sides agree."""
        mirror = self.mirror(task)
        if task.remote_id is None:
            return {} if mirror["done"] else mirror
        agreed = task.remote_snapshot or {}
        return {name: mirror[name] for name in _FIELDS if mirror[name] != agreed.get(name)}

    # --- From the service ---------------------------------------------------------

    def _take_over(self, task: models.PlannerTask, remote: RemoteTask, parents: dict[str, int]) -> None:
        theirs = {
            "title": remote.title,
            "notes": _notes(remote.notes),
            "done": remote.done,
            "due": _iso(remote.due),
            # A parent that Janus does not know was finished before Janus came.
            "parent": remote.parent if remote.parent in parents else None,
        }
        ours, agreed = self.mirror(task), {"done": False, **(task.remote_snapshot or {})}
        news = {
            name
            for name in _FIELDS
            if theirs[name] != agreed.get(name) and ours[name] == agreed.get(name)  # Janus did not change it too
        }
        if "title" in news:
            task.title = remote.title
        if "notes" in news:
            task.description = theirs["notes"]
        if "due" in news:
            midnight = datetime.combine(remote.due, time(0), self.zone) if remote.due else None
            task.due_at = midnight.astimezone(UTC).replace(tzinfo=None) if midnight else None
        if "parent" in news:
            task.parent_task_id = parents[theirs["parent"]] if theirs["parent"] else None
        if "done" in news:
            task.status = models.TaskStatus.DONE if remote.done else models.TaskStatus.TODO
            task.completed_at = utcnow() if remote.done else None
            thread_todos.follow_task(self.db, task, was_done=not remote.done)
        is_same_day = "due" in news or ours["due"] == theirs["due"]
        self._agree(task, remote, {**theirs, "due_at": _iso(task.due_at) if is_same_day else _CHANGED_DUE})

    def _agree(self, task: models.PlannerTask, remote: RemoteTask, snapshot: dict[str, Any]) -> None:
        link = {
            "remote_id": remote.id,
            "remote_list_id": remote.list_id,
            "remote_list_name": remote.list_name,
            "remote_url": remote.url,
            "remote_snapshot": snapshot,
        }
        if all(getattr(task, name) == value for name, value in link.items()):
            return
        if not self.db.is_modified(task):
            flag_modified(task, "updated_at")  # only the bookkeeping changes: keep the date
        for name, value in link.items():
            setattr(task, name, value)

    def _leaving(self) -> set[str]:
        """The tasks that were moved away from here and are about to be deleted."""
        task = models.PlannerTask
        moved = self.db.query(task.moved_from).filter(task.user_id == self.user_id, task.moved_from.is_not(None))
        return {origin["id"] for (origin,) in moved if origin["backend"] == self.backend.id}

    def pull(self, *, baseline: bool) -> list[PendingPlannerEvent]:
        """Take over what is new, changed, finished or deleted at the service, and commit."""
        listed = self.client.open_tasks()
        self.db.expire_all()
        leaving = self._leaving()
        listed = [remote for remote in listed if remote.id not in leaving]
        seen = {remote.id for remote in listed}
        absent = [
            (task.remote_list_id, task.remote_id)
            for task in self.rows()
            if task.remote_id and task.remote_id not in seen and not (task.remote_snapshot or {}).get("done")
        ]
        self.db.commit()  # no open transaction while waiting for the service
        found = {task_id: self.client.get(list_id, task_id) for list_id, task_id in absent}
        self.db.expire_all()

        pending: list[PendingPlannerEvent] = []
        known = {task.remote_id: task for task in self.rows() if task.remote_id}
        # A task that was saved at the service just before Janus could note it, or that is on both sides anyway.
        unsaved = [task for task in self.rows() if not task.remote_id and task.status != models.TaskStatus.DONE]
        for remote in listed:
            if remote.id in known:
                continue
            theirs = (remote.title, _iso(remote.due), remote.notes)
            task = next((t for t in unsaved if is_same((t.title, self.day(t.due_at), t.description), theirs)), None)
            if task is not None:
                unsaved.remove(task)
            else:
                task = models.PlannerTask(
                    user_id=self.user_id,
                    title=remote.title,
                    backend=self.backend.id,
                    source=models.PlannerItemSource.IMPORTED,
                    status=models.TaskStatus.TODO,
                )
                self.db.add(task)
                pending.append(PendingPlannerEvent(TriggerEvent.PLANNER_TASK_CREATED, task))
            known[remote.id] = task
        self.db.flush()
        ids = {remote_id: task.id for remote_id, task in known.items()}
        new = {id(item.record) for item in pending}
        for remote in [*listed, *(remote for remote in found.values() if remote is not None)]:
            task = known.get(remote.id)
            if task is None:
                continue
            before = planner_trigger_events.task_state(task)
            self._take_over(task, remote, ids)
            changed = planner_trigger_events.changes(before, planner_trigger_events.task_state(task))
            if changed and id(task) not in new:
                pending.append(PendingPlannerEvent(TriggerEvent.PLANNER_TASK_CHANGED, task, changed))
        self.db.commit()
        for remote_id, remote in found.items():
            if remote is None and remote_id in known:
                planner_item_deletion.delete_local_task(self.db, self.user_id, known[remote_id].id)
        return [] if baseline else pending

    # --- To the service -----------------------------------------------------------

    def _reload(self, task_id: int) -> models.PlannerTask | None:
        self.db.commit()
        return self.db.get(models.PlannerTask, task_id, populate_existing=True)

    def _send(self, task: models.PlannerTask) -> None:
        news = self.unsent(task)
        if not news:
            return
        task_id, list_id, remote_id = task.id, task.remote_list_id, task.remote_id
        agreed = {**self.mirror(task), "due_at": _iso(task.due_at)}
        changes = {**news, "due": date.fromisoformat(news["due"]) if news.get("due") else None}
        if "due" not in news:
            del changes["due"]
        if remote_id is None:
            changes = {name: value for name, value in changes.items() if value}
            if changes.get("parent"):
                changes["list_id"] = task.parent.remote_list_id
        self.db.commit()  # no open transaction while waiting for the service
        remote = None
        if remote_id is None:
            remote = self.client.create(changes)
        else:
            self.client.update(list_id, remote_id, changes)
        row = self._reload(task_id)
        if row is None:  # deleted in the meantime
            if remote is not None:
                self.client.delete(remote.list_id, remote.id)
            return
        if remote is not None:
            self._agree(row, remote, agreed)
        else:
            row.remote_snapshot = agreed
            flag_modified(row, "updated_at")
        self.db.commit()

    def push(self) -> None:
        """Send everything the service does not know yet; the first refusal is raised after the rest was tried."""
        above = {task.id: task.parent_task_id for task in self.rows()}

        def depth(task_id: int) -> int:
            steps, parent = 0, above.get(task_id)
            while parent is not None and steps < len(above):
                steps, parent = steps + 1, above.get(parent)
            return steps

        refusal: TaskListError | None = None
        for task_id in sorted(above, key=lambda task_id: (depth(task_id), task_id)):
            task = self.db.get(models.PlannerTask, task_id)
            if task is None:
                continue
            title = task.title
            try:
                self._send(task)
            except TaskGoneError:
                self.db.rollback()
                planner_item_deletion.delete_local_task(self.db, self.user_id, task_id)
            except TaskListError as exc:
                self.db.rollback()
                if exc.stops_sync:
                    raise
                refusal = refusal or TaskListError(f"“{title}” was not saved. {exc}")
        if refusal is not None:
            raise refusal

    def delete_original(self, origin: dict[str, Any]) -> None:
        """Delete what a moved task left here, but never an assigned one: that would delete the assignment."""
        original = self.client.get(origin["list_id"], origin["id"])
        if original is not None and not original.assigned:
            self.client.delete(origin["list_id"], origin["id"])

    def clear_originals(self) -> None:
        """Delete the originals of moved tasks here, once the task is safe at its new place."""
        task = models.PlannerTask
        moved = self.db.query(task).filter(task.user_id == self.user_id, task.moved_from.is_not(None)).all()
        for row in moved:
            origin = row.moved_from
            is_safe = row.backend == task_backends.LOCAL or row.remote_id is not None
            if not origin or origin["backend"] != self.backend.id or not is_safe:
                continue
            row_id = row.id
            self.db.commit()
            self.delete_original(origin)
            kept = self._reload(row_id)
            if kept is not None:
                kept.moved_from = None
                flag_modified(kept, "updated_at")
                self.db.commit()


@contextmanager
def _side(db: Session, user_id: int, backend: RemoteBackend) -> Iterator[_Side]:
    zone = ZoneInfo(coach_setup.owner_timezone(db, user_id))
    client = task_backends.client(db, user_id, backend, zone)
    try:
        yield _Side(db, user_id, backend, client, zone)
    finally:
        client.close()


def pull(db: Session, user_id: int, backend: RemoteBackend) -> None:
    """Fetch the user's tasks of a backend, without sending any."""
    with syncing(db, user_id), _side(db, user_id, backend) as side:
        side.pull(baseline=True)


def sync(db: Session, account: models.PlannerAccount, backend: RemoteBackend) -> list[PendingPlannerEvent]:
    """Bring both sides together; returns the ``planner.*`` events of what the service had to tell."""
    user_id, baseline = account.user_id, account.last_sync_at is None
    with syncing(db, user_id):
        with _side(db, user_id, backend) as side:
            pending = side.pull(baseline=baseline)
            side.push()
        _clear_originals(db, user_id)
        return pending


def _clear_originals(db: Session, user_id: int) -> None:
    task = models.PlannerTask
    moved = db.query(task.moved_from).filter(task.user_id == user_id, task.moved_from.is_not(None)).all()
    for backend_id in {origin["backend"] for (origin,) in moved if origin}:
        backend = task_backends.REMOTE[backend_id]
        with _reporting(db, user_id, backend), _side(db, user_id, backend) as side:
            side.clear_originals()


@contextmanager
def _reporting(db: Session, user_id: int, backend: RemoteBackend) -> Iterator[None]:
    """Show a refusal at the backend's planner source instead of raising it."""
    message = None
    try:
        yield
    except TaskListError as exc:
        db.rollback()
        logger.warning("Sending tasks to %s failed for user %s: %s", backend.label, user_id, exc)
        message = str(exc)
    account = task_backends.account_of(db, user_id, backend)
    if account is not None and account.last_sync_error != message:
        account.last_sync_error = message
        db.commit()


def send_changes(db: Session, user_id: int) -> None:
    """Send what changed in Janus; a failure is shown at the planner source, and the next sync tries again."""
    backend = task_backends.REMOTE.get(task_backends.current(db, user_id))
    with syncing(db, user_id):
        if backend is not None:
            with _reporting(db, user_id, backend), _side(db, user_id, backend) as side:
                side.push()
        _clear_originals(db, user_id)


def unsent_count(db: Session, user_id: int) -> int:
    """How many tasks still have to be sent to the chosen service."""
    backend = task_backends.REMOTE.get(task_backends.current(db, user_id))
    if backend is None:
        return 0
    zone = ZoneInfo(coach_setup.owner_timezone(db, user_id))
    side = _Side(db, user_id, backend, _Offline(backend.id == task_backends.GOOGLE), zone)  # type: ignore[arg-type]
    return sum(bool(side.unsent(task)) for task in side.rows())


class _Offline:
    """Stands in for the service where only the rows in Janus are looked at."""

    def __init__(self, has_subtasks: bool) -> None:
        self.has_subtasks = has_subtasks


def delete_task(db: Session, user_id: int, task_id: int) -> bool:
    """Delete a task in Janus and at its service; ``False`` if missing or foreign.

    Raises:
        TaskListError: If the service refused, in which case the task is kept.
    """
    with syncing(db, user_id):
        db.expire_all()
        task = models.PlannerTask
        row = db.query(task).filter(task.id == task_id, task.user_id == user_id).first()
        if row is None:
            return False
        place = (row.backend, row.remote_list_id, row.remote_id) if row.remote_id else None
        origin = row.moved_from
        db.commit()
        if place:
            with _side(db, user_id, task_backends.REMOTE[place[0]]) as side:
                side.client.delete(place[1], place[2])
        if origin:
            with _side(db, user_id, task_backends.REMOTE[origin["backend"]]) as side:
                side.delete_original(origin)
        return planner_item_deletion.delete_local_task(db, user_id, task_id)


# --- Right after a change ---------------------------------------------------------


class _Sender:
    """One background thread that sends changes; users with several changes in a row are served once."""

    def __init__(self) -> None:
        self._waiting: set[int] = set()
        self._wake = threading.Condition()
        self._thread: threading.Thread | None = None

    def request(self, user_ids: set[int]) -> None:
        with self._wake:
            self._waiting |= user_ids
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="task-sync", daemon=True)
                self._thread.start()
            self._wake.notify()

    def _run(self) -> None:
        while True:
            with self._wake:
                while not self._waiting:
                    self._wake.wait()
                user_id = self._waiting.pop()
            db = database.SessionLocal()
            try:
                send_changes(db, user_id)
            except Exception:
                logger.exception("Sending the tasks of user %s failed", user_id)
            finally:
                db.close()


_sender = _Sender()


def request_send(user_id: int) -> None:
    """Send the user's changes in the background."""
    _sender.request({user_id})


def _after_flush(session: Session, _context: Any) -> None:
    if session.info.get(_SYNCING):
        return
    for row in (*session.new, *session.dirty):
        if isinstance(row, models.PlannerTask) and row.backend != task_backends.LOCAL:
            session.info.setdefault(_CHANGED, set()).add(row.user_id)


def _after_commit(session: Session) -> None:
    users = session.info.pop(_CHANGED, None)
    if users:
        _sender.request(users)


def _after_rollback(session: Session) -> None:
    session.info.pop(_CHANGED, None)


def install() -> None:
    """Attach the session listeners once per process (idempotent)."""
    listeners = {"after_flush": _after_flush, "after_commit": _after_commit, "after_rollback": _after_rollback}
    for name, listener in listeners.items():
        if not event.contains(Session, name, listener):
            event.listen(Session, name, listener)
