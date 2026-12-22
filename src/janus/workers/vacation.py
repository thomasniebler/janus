"""Vacation loop: collects while owners are away, queues the urgent check and the digest, proposes vacations."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from janus import builtin_triggers, database, event_logger, models
from janus import trigger_definition_service as definitions
from janus.config import settings
from janus.services import secretary_service, vacation_collect, vacation_digest, vacation_service
from janus.services.whatsapp_service import WhatsAppService
from janus.trigger_service import ACTIVE_TRIGGER_STATUSES
from janus.triggers import TriggerKind
from janus.worker_manager import worker_manager

WORKER_LABEL = "vacation"
CHECK_INTERVAL_SECONDS = 60
#: Shortest time between two urgent checks, and between two attempts at the digest.
WATCH_INTERVAL = timedelta(minutes=15)
DIGEST_RETRY = timedelta(minutes=30)
#: After this long without a digest from the model, Janus delivers the held items as plain lists.
DIGEST_DEADLINE = timedelta(hours=3)
DETECT_INTERVAL = timedelta(hours=6)
#: Copies of chat messages and calendar changes are deleted this long after the digest.
KEEP_ITEMS = timedelta(days=30)
_SOURCE = "Vacation"
logger = logging.getLogger(__name__)

#: When each user's calendars were last searched for vacations; a restart searches again.
_last_detection: dict[int, datetime] = {}


def _has_active_run(db: Session, definition: models.TriggerDefinition) -> bool:
    return (
        db.query(models.RuntimeTrigger.id)
        .filter(
            models.RuntimeTrigger.definition_id == definition.id,
            models.RuntimeTrigger.status.in_(ACTIVE_TRIGGER_STATUSES),
        )
        .first()
        is not None
    )


def _queue(db: Session, user_id: int, key: str, period: models.VacationPeriod, now: datetime) -> bool:
    """Queue one run of a vacation built-in unless one is still waiting or running."""
    builtin_triggers.ensure_builtin_definitions(db, user_id)
    definition = definitions.get_builtin_definition(db, user_id, key)
    if definition is None or not definition.enabled or _has_active_run(db, definition):
        return False
    definitions.enqueue_definition_run(
        db,
        definition,
        occurrence_key=f"vacation:{period.id}:{now.isoformat()}",
        kind=TriggerKind.SCHEDULED,
        source="vacation",
    )
    return True


def _retry_alerts(db: Session, user: models.User, period: models.VacationPeriod, now: datetime) -> None:
    """Send the urgent alerts WhatsApp could not deliver when they were written, within the daily cap."""
    unsent = (
        db.query(models.VacationItem)
        .filter(
            models.VacationItem.period_id == period.id,
            models.VacationItem.source == vacation_service.SOURCE_ALERT,
            models.VacationItem.sent_at.is_(None),
        )
        .order_by(models.VacationItem.id)
        .all()
    )
    for item in unsent:
        if not secretary_service.whatsapp_alerts_ready(db, user.id):
            return
        since = now - secretary_service.WHATSAPP_ALERT_WINDOW
        if secretary_service.whatsapp_alerts_since(db, user.id, since) >= secretary_service.MAX_WHATSAPP_ALERTS_PER_DAY:
            return
        preference = secretary_service.get_preference(db, user.id)
        service = WhatsAppService(db)
        accounts = sorted((a for a in service.list_accounts(user) if a.is_enabled), key=lambda a: a.id)
        if preference is None or not accounts:
            return
        try:
            _conversation, sent = service.send_text(
                user, item.text, phone_number=preference.secretary_whatsapp_number, account_id=accounts[0].id
            )
        except Exception as error:  # noqa: BLE001 - still offline: the next pass tries again
            db.rollback()
            logger.info("An urgent vacation alert is still waiting for WhatsApp: %s", error.__class__.__name__)
            return
        sent.origin_trigger_id = f"vacation-alert:{item.id}"  # counts towards the daily cap
        item.sent_at = now
        db.commit()


def _watch(db: Session, user: models.User, period: models.VacationPeriod, now: datetime) -> None:
    if not settings.runtime_trigger_worker_enabled or not secretary_service.whatsapp_alerts_ready(db, user.id):
        return
    if period.watch_queued_at is not None and now - period.watch_queued_at < WATCH_INTERVAL:
        return
    batch = vacation_digest.watch_batch(db, user.id, period, now)
    if not batch.entries:
        # Only ignored or suspicious content: nothing to judge, so move on without a model call.
        period.watched_email_id, period.watched_item_id = batch.email_id, batch.item_id
        db.commit()
    elif _queue(db, user.id, builtin_triggers.BUILTIN_VACATION_WATCH, period, now):
        period.watch_queued_at = now
        db.commit()


def _digest(db: Session, user: models.User, period: models.VacationPeriod, now: datetime) -> None:
    if period.digest_requested_at is None:
        vacation_collect.collect(db, user, period, now, force=True)
        period.digest_requested_at = now
        db.commit()
    definition = definitions.get_builtin_definition(db, user.id, builtin_triggers.BUILTIN_VACATION_DIGEST)
    disabled = definition is not None and not definition.enabled
    if not settings.runtime_trigger_worker_enabled or disabled or now - period.digest_requested_at >= DIGEST_DEADLINE:
        if definition is not None:
            definitions.cancel_pending_runs(db, definition)
        vacation_digest.deliver_plain(db, user.id, period)
        event_logger.log(models.EventType.INFO, _SOURCE, "Vacation digest delivered without a model", user_id=user.id)
        return
    is_due = period.digest_queued_at is None or now - period.digest_queued_at >= DIGEST_RETRY
    if is_due and _queue(db, user.id, builtin_triggers.BUILTIN_VACATION_DIGEST, period, now):
        period.digest_queued_at = now
        db.commit()


def _detect(db: Session, user: models.User, now: datetime) -> None:
    last = _last_detection.get(user.id)
    if last is not None and now - last < DETECT_INTERVAL:
        return
    _last_detection[user.id] = now
    briefing = definitions.get_builtin_definition(db, user.id, builtin_triggers.BUILTIN_BRIEFING)
    vacation_collect.propose_from_calendar(db, user, briefing.timezone if briefing else "UTC", now)


def _purge(db: Session, user_id: int, now: datetime) -> None:
    old = (
        db.query(models.VacationPeriod.id)
        .filter(models.VacationPeriod.user_id == user_id, models.VacationPeriod.delivered_at < now - KEEP_ITEMS)
        .scalar_subquery()
    )
    deleted = (
        db.query(models.VacationItem).filter(models.VacationItem.period_id.in_(old)).delete(synchronize_session=False)
    )
    if deleted:
        db.commit()


def check_user(db: Session, user: models.User, now: datetime) -> None:
    """Do whatever is due for one user."""
    due = vacation_service.due_period(db, user.id, now)
    if due is not None:
        _digest(db, user, due, now)
    active = vacation_service.active_period(db, user.id, now)
    if active is not None:
        vacation_collect.collect(db, user, active, now)
        _retry_alerts(db, user, active, now)
        _watch(db, user, active, now)
    else:
        _detect(db, user, now)
    _purge(db, user.id, now)


def run_vacation_check(now: datetime | None = None) -> None:
    """Check every user once; one user's failure does not stop the others."""
    db = database.SessionLocal()
    try:
        for (user_id,) in db.query(models.User.id).order_by(models.User.id).all():
            with event_logger.owned_by(user_id):
                try:
                    user = db.get(models.User, user_id)
                    if user is not None:
                        check_user(db, user, now or vacation_service.naive_now())
                except Exception as error:  # noqa: BLE001 - see the docstring
                    db.rollback()
                    logger.exception("The vacation check of user %s failed", user_id)
                    event_logger.log(
                        models.EventType.ERROR,
                        _SOURCE,
                        f"Vacation check failed: {type(error).__name__}",
                        user_id=user_id,
                    )
    finally:
        db.close()


def vacation_loop() -> None:
    """Run :func:`run_vacation_check` once a minute."""
    while True:
        try:
            run_vacation_check()
        except Exception:
            logger.exception("Vacation check failed")
        finally:
            worker_manager.heartbeat(WORKER_LABEL)
        time.sleep(CHECK_INTERVAL_SECONDS)
