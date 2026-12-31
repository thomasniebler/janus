"""Fetches the user's tasks from their to-do service soon after they look at them.

The planner worker asks every few minutes; opening a page with tasks asks right away. The page is refreshed by
``domain_changes`` once something new arrived, so nobody waits for the service.
"""

from __future__ import annotations

import logging
import threading
import time

from sqlalchemy.orm import Session

from janus import database
from janus.services import task_backends

logger = logging.getLogger(__name__)

#: A page that stays open asks again and again; the service is asked at most this often per user.
PAUSE_SECONDS = 120

_asked: dict[int, float] = {}
_lock = threading.Lock()


def _run(user_id: int) -> None:
    # Imported lazily: the planner service imports the task services.
    from janus.planner_service import PlannerService

    db = database.SessionLocal()
    try:
        PlannerService(db).sync_task_backends(user_id)
    except Exception:
        logger.exception("Fetching the tasks of user %s failed", user_id)
    finally:
        db.close()


def request(db: Session, user_id: int) -> bool:
    """Fetch the user's tasks in the background, unless that happened a moment ago; returns whether it started."""
    if task_backends.current(db, user_id) not in task_backends.REMOTE:
        return False
    now = time.monotonic()
    with _lock:
        if now - _asked.get(user_id, float("-inf")) < PAUSE_SECONDS:
            return False
        _asked[user_id] = now
    threading.Thread(target=_run, args=(user_id,), name=f"task-refresh-{user_id}", daemon=True).start()
    return True
