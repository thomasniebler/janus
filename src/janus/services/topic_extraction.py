"""What a model is shown to find a mail's topics, and the call for a mail that was stored without a reading.

The mail path reads a mail once (``mail/reading.py``) and hands the topics it found to
``TopicService.capture_email_topics``. Everything else that files a stored mail under topics asks here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from janus import models, reminder_service

if TYPE_CHECKING:
    from janus.services.topic_service import TopicService


def known_topics(
    service: TopicService, user_id: int, preference: models.TopicTrackingPreference
) -> dict[str, list[dict[str, Any]]]:
    """The active and watched topics whose dedupe hints a model should reuse."""
    settings = service._ensure_settings()  # noqa: SLF001 - the service's own settings row
    limit = min(preference.max_active_topics, settings.topic_tracking_max_context_topics)
    known = service.build_extraction_context_topics(user_id, limit=limit)
    return {"active_topics": known["active"], "watched_topics": known["candidate"]}


def context_for(service: TopicService, user_id: int) -> dict[str, list[dict[str, Any]]] | None:
    """What a reading of a new mail is shown about the user's topics; ``None`` when they track none."""
    if not service._ensure_settings().topic_tracking_available:  # noqa: SLF001
        return None
    preference = service.get_or_create_preference(user_id)
    return known_topics(service, user_id, preference) if preference.enabled else None


def extract(
    service: TopicService,
    email_record: models.EmailRecord,
    preference: models.TopicTrackingPreference,
    planner_context: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Ask the model for the topics of one stored mail."""
    user_id = preference.user_id
    reminder_context = (
        reminder_service.ReminderService(service.db).build_email_context(user_id, email_record.received_at)
        if preference.reminder_linking_enabled
        else {}
    )
    return service._get_llm().extract_email_topics(  # noqa: SLF001 - the service's model for small jobs
        {
            "account_id": email_record.account_id,
            "message_id": email_record.message_id,
            "sender": email_record.sender,
            "subject": email_record.subject,
            "snippet": email_record.snippet,
            "body": email_record.body,
            "received_at": email_record.received_at,
            "priority": email_record.priority.value,
        },
        {
            **known_topics(service, user_id, preference),
            "planner_context": planner_context or {},
            "reminder_context": reminder_context,
        },
    )
