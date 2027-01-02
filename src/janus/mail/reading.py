"""One reading per mail: everything a model says about a new mail comes from a single call.

The mail path used to ask four times about each mail: its priority, then reminders, topics and planner
suggestions. :func:`read` asks once (``services/mail_reading.py``), with what Janus knows around the mail, and
:func:`store_reminders`, :func:`store_topics` and :func:`store_suggestions` store what the answer holds through
the same services the four calls fed. Mail that arrives with
a priority from a user's rule is read too, for what follows from it; the rule's priority stays.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from janus import llm_service, models, reminder_service
from janus.mail import corrections as mail_corrections
from janus.mail import signals as mail_signals
from janus.mail.incoming_mail import IncomingMail
from janus.services import topic_extraction
from janus.services.local_planner_service import LocalPlannerService
from janus.services.topic_service import TopicService


@dataclass(frozen=True)
class Reading:
    """What the model said about one mail."""

    priority: models.Priority
    reasoning: str
    confidence: models.ConfidenceLevel
    needs_reply: bool = False
    reminders: list[dict[str, Any]] = field(default_factory=list)
    topics: list[dict[str, Any]] = field(default_factory=list)
    suggestions: list[dict[str, Any]] = field(default_factory=list)


def context(
    db: Session, user_id: int | None, mail: IncomingMail, planner_context: dict[str, Any] | None
) -> dict[str, Any]:
    """What the model is shown around the mail: the planner, open reminders and, if tracked, known topics."""
    found: dict[str, Any] = {
        "planner": planner_context or {},
        "reminders": reminder_service.ReminderService(db).build_email_context(user_id, mail.received_at),
    }
    topics = topic_extraction.context_for(TopicService(db), user_id) if user_id is not None else None
    if topics is not None:
        found["topics"] = topics
    return found


def read(
    llm: llm_service.LLMService,
    mail: IncomingMail,
    around: dict[str, Any],
    *,
    signals: mail_signals.MailSignals | None = None,
    corrections: mail_corrections.Corrections | None = None,
    guidance: str | None = None,
) -> Reading:
    """Ask the model once about ``mail``. Raises what the call raises."""
    known = [*(signals.lines() if signals else ()), *(corrections.lines() if corrections else ())]
    data = {**mail.summary(), "signals": known, "corrections": corrections.examples_text() if corrections else ""}
    return Reading(**llm.read_email(data, around, system_prompt=guidance))


def store_reminders(db: Session, email: models.EmailRecord, reading: Reading) -> None:
    """The reminders the reading found; none for mail the user does not want."""
    if reading.reminders and email.priority not in {models.Priority.SPAM, models.Priority.IGNORE}:
        reminder_service.ReminderService(db).persist_email_reminders(email, reading.reminders)
    db.commit()


def store_topics(db: Session, email: models.EmailRecord, reading: Reading, around: dict[str, Any]) -> None:
    """The topics the reading found, beside the ones the mail's own words put it under."""
    user_id = email.account.user_id if email.account is not None else None
    TopicService(db).capture_email_topics(
        email, user_id=user_id, planner_context=around.get("planner"), candidates=reading.topics
    )
    db.commit()


def store_suggestions(db: Session, email: models.EmailRecord, reading: Reading) -> None:
    """The planner suggestions the reading found, as pending suggestions of the mail's owner."""
    user_id = email.account.user_id if email.account is not None else None
    if user_id is not None and reading.suggestions:
        LocalPlannerService(db).record_email_suggestions(email, reading.suggestions, user_id=user_id)
