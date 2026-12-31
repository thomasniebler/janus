"""Planner synchronization worker loop."""

import time

from janus import event_logger, models, planner_service
from janus.services import task_sending

#: Tasks are fetched from the to-do service that holds them this often, everything else in every sixth round.
TASKS_INTERVAL_SECONDS = 300
_ROUNDS_PER_FULL_SYNC = 6


def _sync(*, is_full: bool) -> None:
    service = planner_service.PlannerService()
    try:
        if not is_full:
            service.sync_task_backends()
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
        time.sleep(TASKS_INTERVAL_SECONDS)
