"""Sends changed tasks to the user's to-do service right after they are saved, in the background."""

from __future__ import annotations

import logging
import threading
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from janus import database, models
from janus.services import task_backends, task_sync

logger = logging.getLogger(__name__)

_CHANGED = "janus_task_sync_users"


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
                task_sync.send_changes(db, user_id)
            except Exception:
                logger.exception("Sending the tasks of user %s failed", user_id)
            finally:
                db.close()


_sender = _Sender()


def request_send(user_id: int) -> None:
    """Send the user's changes in the background."""
    _sender.request({user_id})


def _after_flush(session: Session, _context: Any) -> None:
    if session.info.get(task_sync.SYNCING):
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
