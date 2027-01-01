"""What the notification gate held back for Telegram, sent in one message once the gate lets it through.

The scheduler tick calls :func:`release`. See
``docs/docs/tech-spec/background-workers-runtime.md#notification-gate``.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from janus import models
from janus.services import notification_gate, telegram_service

logger = logging.getLogger("janus")

#: Telegram takes 4096 characters a message.
MAX_GATHERED_CHARS = 3500


def release(db: Session) -> int:
    """Send every owner what the gate held back, in one message; returns how many owners got theirs."""
    sent = 0
    for user_id, rows in notification_gate.waiting(db, telegram_service.CHANNEL).items():
        bot = db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user_id).first()
        if bot is None or not bot.enabled or not bot.chat_id:
            notification_gate.released(db, rows)  # nobody to tell any more; the conversations stay
            db.commit()
            continue
        if notification_gate.verdict(db, user_id, "gathered") != notification_gate.SEND:
            continue
        try:
            telegram_service.send_counted(db, bot, _gathered(rows))
        except telegram_service.TelegramError as exc:
            db.rollback()
            logger.warning("Held messages of user %s did not reach Telegram: %s", user_id, exc)
            continue
        notification_gate.released(db, rows)
        db.commit()
        sent += 1
    return sent


def _gathered(rows: list[models.HeldMessage]) -> str:
    """One message for everything that was held back, cut to what Telegram takes."""
    if len(rows) == 1:
        return _line(rows[0])
    text = f"{len(rows)} messages waited for you:\n\n" + "\n\n".join(_line(row) for row in rows)
    return text if len(text) <= MAX_GATHERED_CHARS else text[:MAX_GATHERED_CHARS] + "… (the rest is in Janus)"


def _line(row: models.HeldMessage) -> str:
    return str(row.text) if row.origin == "Janus" else f"{row.origin}: {row.text}"


__all__ = ["release"]
