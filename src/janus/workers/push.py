"""Web Push worker loop: tells subscribed devices about new inbox items (``services/push_subscription_service.py``)."""

import logging
import time

from janus import database, event_logger, models
from janus.services.push_subscription_service import PushSubscriptionService
from janus.worker_manager import worker_manager

WORKER_LABEL = "web-push"
CHECK_INTERVAL_SECONDS = 60
_SOURCE = "WebPush"
logger = logging.getLogger(__name__)


def run_push_check() -> int:
    """Check every user with a subscription once; return how many notifications went out."""
    db = database.SessionLocal()
    sent = 0
    try:
        service = PushSubscriptionService(db)
        for user_id in service.user_ids_with_subscriptions():
            user = db.get(models.User, user_id)
            if user is None:
                continue
            owner_token = event_logger.bind_owner(user_id)
            try:
                sent += service.notify_new_items(user)
            except Exception as error:  # noqa: BLE001 - one user's failure must not stop the others
                db.rollback()
                event_logger.log(
                    models.EventType.WARNING,
                    _SOURCE,
                    f"Inbox notifications failed: {type(error).__name__}",
                    user_id=user_id,
                )
            finally:
                event_logger.release_owner(owner_token)
    finally:
        db.close()
    return sent


def web_push_loop() -> None:
    """Run :func:`run_push_check` once a minute."""
    while True:
        try:
            run_push_check()
        except Exception:
            logger.exception("Web Push check failed")
        finally:
            worker_manager.heartbeat(WORKER_LABEL)
        time.sleep(CHECK_INTERVAL_SECONDS)
