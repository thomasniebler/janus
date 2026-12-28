"""Mail in the chat: the ``mail`` UI block, and the relevant mail beside the chat.

Janus shows a stored mail as a card with ``render_ui`` and may put a draft of the reply on it. The model names the
mail and writes the note and the draft; subject, sender, address and date come from the user's own mailbox
(:func:`fill`), so a card cannot claim to be a mail it is not. The reply leaves only when the user presses *Send
reply* (:func:`settle`), as text the user saw, to the address the card names.

The block's row keeps the outcome like a question's (``services/chat_questions.py``): ``answered_at`` set, and
``answer`` holds the text that was sent, or nothing for *Skip*.

``emails.needs_reply`` is set by Janus while it processes a new mail (``set_email_priority``) and cleared by a sent
reply or a skip (:func:`relevant`, :func:`drop_reply`).
"""

from __future__ import annotations

from datetime import timedelta
from email.utils import parseaddr
from typing import Any

from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services import ui_blocks
from janus.services.email_sender import EmailSender
from janus.services.email_service import EmailService
from janus.time_utils import utcnow

MAIL = "mail"
MAX_REPLY_CHARS = 20_000
#: How long a mail that waits for an answer stays beside the chat.
NEEDS_REPLY_WINDOW = timedelta(days=14)
#: How far back the other mail beside the chat reaches.
RECENT_WINDOW = timedelta(hours=48)
#: Mails of each kind beside the chat.
MAX_RELEVANT = 20
#: Settled cards a chat turn is told about, newest first.
MAX_OUTCOMES_IN_NOTE = 10

_REPLY_PREFIXES = ("re:", "aw:")
_UNWANTED = (models.Priority.SPAM, models.Priority.IGNORE)


class MailCardError(ValueError):
    """The card does not exist, or cannot be answered as asked."""


class MailCardAnsweredError(MailCardError):
    """The card was already answered or skipped."""


class MailNotSentError(MailCardError):
    """The mail server did not take the reply; the card stays open."""


def reply_address(sender: str | None) -> str | None:
    """The address a reply to ``sender`` goes to, or ``None`` when it names none."""
    address = parseaddr(sender or "")[1].strip()
    return address if "@" in address.strip("@") else None


def reply_subject(subject: str | None) -> str:
    """The subject of a reply."""
    cleaned = " ".join((subject or "").split())
    return cleaned if cleaned.lower().startswith(_REPLY_PREFIXES) else f"Re: {cleaned}".strip()


def fill(db: Session, user_id: int, block: dict[str, Any]) -> dict[str, Any]:
    """Return a validated ``mail`` block with what the mailbox says about the mail; other blocks unchanged."""
    if block.get("type") != MAIL:
        return block
    email = EmailService(db).get_email_for_user(block["email_id"], user_id)
    if email is None:
        raise ui_blocks.UIBlockError(f"email {block['email_id']} not found; email_id is the id of a stored email")
    address = reply_address(email.sender)
    if block.get("draft") and address is None:
        raise ui_blocks.UIBlockError("this mail names no address to reply to; show it without a draft")
    filled = {
        **block,
        "mail": {
            "subject": (email.subject or "").strip()[:300],
            "sender": (email.sender or "").strip()[:300],
            "reply_to": address,
            "received_at": email.received_at.isoformat() if email.received_at else None,
        },
    }
    ui_blocks.check_size(filled)
    return filled


def _card(db: Session, conversation: models.Conversation, block_id: str) -> models.ConversationUIBlock:
    row = (
        db.query(models.ConversationUIBlock)
        .join(models.ConversationMessage)
        .filter(
            models.ConversationMessage.conversation_id == conversation.id,
            models.ConversationUIBlock.block_type == MAIL,
            models.ConversationUIBlock.block_id == block_id,
        )
        .first()
    )
    if row is None:
        raise MailCardError("no such mail card")
    return row


def _claim(db: Session, row: models.ConversationUIBlock, answer: str | None) -> None:
    """Close the card for exactly one press: a second one, here or on another device, sends nothing."""
    claimed = (
        db.query(models.ConversationUIBlock)
        .filter(models.ConversationUIBlock.id == row.id, models.ConversationUIBlock.answered_at.is_(None))
        .update({"answered_at": utcnow(), "answer": answer}, synchronize_session=False)
    )
    db.commit()
    if not claimed:
        raise MailCardAnsweredError("this mail was already answered or skipped")


def settle(
    db: Session, conversation: models.Conversation, block_id: str, reply: str | None
) -> models.ConversationUIBlock:
    """Send ``reply`` to the mail's sender and keep it on the card; ``None`` skips the mail."""
    row = _card(db, conversation, block_id)
    user_id = int(conversation.user_id)
    email = EmailService(db).get_email_for_user(row.payload["email_id"], user_id)
    text = None if reply is None else reply.strip()
    if text is not None:
        address = row.payload["mail"].get("reply_to")
        # SQLite gives a deleted mail's id to a later one, which must not be answered with this text.
        if email is None or not address or reply_address(email.sender) != address:
            raise MailCardError("this mail can no longer be answered")
        if not text:
            raise MailCardError("the reply is empty")
    _claim(db, row, text)
    if text is not None:
        try:
            EmailSender(db).send(
                user_id=user_id,
                to=[address],
                subject=reply_subject(email.subject),
                body=text,
                reply_to_email_id=email.id,
            )
        except Exception as error:
            db.rollback()
            row.answered_at = row.answer = None
            db.commit()
            detail = str(error) if isinstance(error, ValueError) else "The reply could not be sent."
            raise MailNotSentError(detail) from error
    if email is not None:
        email.needs_reply = False  # a sent reply did so already (``EmailSender``)
    conversation.updated_at = utcnow()  # a change of the conversation, so every open page shows the outcome
    db.commit()
    db.refresh(row)
    return row


def with_outcomes(db: Session, conversation_id: int, message: str) -> str:
    """The model's copy of a chat ``message``, after a note about the mail cards the user settled (never stored)."""
    rows = (
        db.query(models.ConversationUIBlock)
        .join(models.ConversationMessage)
        .filter(
            models.ConversationMessage.conversation_id == conversation_id,
            models.ConversationUIBlock.block_type == MAIL,
            models.ConversationUIBlock.answered_at.is_not(None),
        )
        .order_by(models.ConversationUIBlock.id.desc())
        .limit(MAX_OUTCOMES_IN_NOTE)
    )
    lines = [
        f'- email {row.payload["email_id"]} "{row.payload["mail"]["subject"]}": '
        + (f"the user sent this reply: {' '.join(row.answer.split())[:500]}" if row.answer else "skipped")
        for row in rows
    ]
    if not lines:
        return message
    return "(The user settled these mail cards with their buttons. Do not send or offer these replies again.)\n" + (
        prompt_injection.prepared_context_block("settled mail cards", "\n".join(lines)) + f"\n\n{message}"
    )


def relevant(db: Session, user_id: int) -> dict[str, Any]:
    """The mail beside the chat: what waits for an answer, what is good to know, and how many others came in."""
    now = utcnow()
    mails = EmailService(db).query_emails_for_user(user_id)
    newest = models.EmailRecord.received_at.desc()
    waiting = mails.filter(
        models.EmailRecord.needs_reply.is_(True),
        models.EmailRecord.priority.not_in(_UNWANTED),
        models.EmailRecord.received_at >= now - NEEDS_REPLY_WINDOW,
    )
    recent = mails.filter(
        models.EmailRecord.needs_reply.is_(False), models.EmailRecord.received_at >= now - RECENT_WINDOW
    )
    important = models.EmailRecord.priority == models.Priority.IMPORTANT
    serialize = EmailService(db).serialize_emails
    return {
        "needs_answer": serialize(waiting.order_by(newest).limit(MAX_RELEVANT).all()),
        "good_to_know": serialize(recent.filter(important).order_by(newest).limit(MAX_RELEVANT).all()),
        "other_count": recent.filter(~important).count(),
    }


def drop_reply(db: Session, user_id: int, email_id: int) -> bool:
    """Take a mail off the list of those that need an answer; ``False`` when the user has no such mail."""
    email = EmailService(db).get_email_for_user(email_id, user_id)
    if email is None:
        return False
    email.needs_reply = False
    db.commit()
    return True


__all__ = [
    "MAIL",
    "MAX_REPLY_CHARS",
    "MailCardAnsweredError",
    "MailCardError",
    "MailNotSentError",
    "drop_reply",
    "fill",
    "relevant",
    "reply_address",
    "reply_subject",
    "settle",
    "with_outcomes",
]
