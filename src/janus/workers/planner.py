"""Planner synchronization worker loop."""

import time

from janus import event_logger, models, planner_service
from janus.services import task_sending

#: Every round reads the tasks from the to-do service that holds them, and asks each calendar whether it changed
#: (one small request, ``services/planner_change_checks.py``); a calendar that did is synced at once.
ROUND_SECONDS = 60
#: Everything is synced in every thirtieth round, whatever the calendars say: the fallback, and the only way
#: for sources that cannot be asked.
_ROUNDS_PER_FULL_SYNC = 30


def _sync(*, is_full: bool) -> None:
    service = planner_service.PlannerService()
    try:
        if not is_full:
            service.sync_task_backends()
            service.sync_changed_calendars()
            return
        event_logger.log(models.EventType.INFO, "PlannerSync", "Starting background planner sync.")
        service.sync_all()
        event_logger.log(models.EventType.SUCCESS, "PlannerSync", "Background planner sync completed successfully.")
    finally:
        service.db.close()


def planner_sync_loop():
    """Periodically synchronize planner data, and send changed tasks to their service in between."""
    task_sending.install()
    rounds = 0
    while True:
        try:
            _sync(is_full=rounds % _ROUNDS_PER_FULL_SYNC == 0)
        except Exception as e:
            event_logger.log(models.EventType.ERROR, "PlannerSync", f"Planner sync error: {e}")
        rounds += 1
        time.sleep(ROUND_SECONDS)
