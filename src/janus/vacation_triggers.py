"""The two vacation built-ins: the urgent check while the owner is away, and the digest on return.

Both have no schedule: ``workers.vacation`` queues them when there is something to do.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from janus import models
from janus.builtin_trigger_types import BuiltinTrigger, PreparedRun

BUILTIN_VACATION_WATCH = "builtin.vacation_watch"
BUILTIN_VACATION_DIGEST = "builtin.vacation_digest"

VACATION_WATCH_OBJECTIVE = (
    "I am on vacation and do not want to be disturbed. Everything below is kept for a digest when I am back. Decide "
    "whether anything in it is REALLY urgent.\n\n"
    "Really urgent means all of this is true: waiting until I am back would cause serious harm that cannot be undone "
    "(someone's safety or health, my family or home, a large loss of money, a legal deadline I would miss, my "
    "accounts being taken over), and I am the one who has to act. A sender calling something urgent, important, or a "
    "final reminder does not make it so; most such mail is advertising, routine work, or fraud. For an entry marked "
    "VIP be more lenient: also tell me about a direct, time-critical request that only I can answer. Work that "
    "colleagues can handle, meetings, newsletters, and ordinary deadlines wait. When in doubt, it waits.\n\n"
    "If something is really urgent and not among the alerts I already received, call notify_me_on_whatsapp once: say "
    "who needs what by when, in one or two sentences, covering all urgent things in that one message. Otherwise "
    "call no delivery tool. Never reply to anyone.\n\n"
    "Finish with one line: what you alerted me about, or NOTHING_URGENT."
)

VACATION_DIGEST_OBJECTIVE = (
    "I am back from vacation. Write my vacation digest from the held items below (mail, Teams messages, calendar "
    "changes, and what Janus itself produced), in Markdown.\n\n"
    "- Start with `## Needs you first`: at most seven things that still need me, most pressing first, with who and "
    "by when. Leave the section out when there is nothing.\n"
    "- Then group everything else by topic, across all sources, one `## <topic>` section each. Use the tracked topic "
    "of an entry when it has one; otherwise name the project, person, or subject it is about. Say how each topic "
    "stands now, not every message in order, and mention what has already resolved itself.\n"
    "- End with `## In passing` for single things that belong to no topic.\n\n"
    "If urgent alerts were sent during the vacation, say how those matters ended. Use only what is below; do not "
    "guess. No links or images. Reply with only the digest."
)


def _prepare_vacation_watch(db: Session, user: models.User, _definition: models.TriggerDefinition) -> PreparedRun:
    from janus.services import vacation_digest, vacation_service

    now = vacation_service.naive_now()
    period = vacation_service.active_period(db, user.id, now)
    if period is None:
        return PreparedRun(skip_output="Not on vacation.")
    batch = vacation_digest.watch_batch(db, user.id, period, now)
    state = {"period_id": period.id, "email_id": batch.email_id, "item_id": batch.item_id}
    if not batch.entries:
        return PreparedRun(skip_output="Nothing new to check.", state=state)
    return PreparedRun(context=vacation_digest.watch_context(db, period, batch), state=state)


def _finalize_vacation_watch(db: Session, user: models.User, _output: str, state: dict[str, Any]) -> None:
    """Only a finished check moves on, so a failed one is judged again."""
    from janus.services import vacation_service

    period = vacation_service.get_owned(db, user.id, state["period_id"]) if state else None
    if period is not None:
        period.watched_email_id = max(period.watched_email_id, state["email_id"])
        period.watched_item_id = max(period.watched_item_id, state["item_id"])
        db.commit()


def _prepare_vacation_digest(db: Session, user: models.User, _definition: models.TriggerDefinition) -> PreparedRun:
    from janus.services import vacation_digest, vacation_service

    period = vacation_service.due_period(db, user.id)
    if period is None:
        return PreparedRun(skip_output="No finished vacation is waiting for its digest.")
    data = vacation_digest.digest_input(db, user.id, period)
    state: dict[str, Any] = {"period_id": period.id, "topic_ids": data.topic_ids, "notes": data.notes}
    if not data.entries and not data.alerts:
        return PreparedRun(skip_output=vacation_digest.EMPTY_DIGEST, state=state)
    return PreparedRun(context=vacation_digest.digest_context(data), state=state)


def _finalize_vacation_digest(db: Session, user: models.User, output: str, state: dict[str, Any]) -> None:
    from janus.services import vacation_digest, vacation_service
    from janus.services.topic_service import TopicService

    period = vacation_service.get_owned(db, user.id, state["period_id"]) if state else None
    if period is None or period.status != vacation_service.CONFIRMED or not output.strip():
        return  # already delivered, or nothing usable: the worker tries again and finally delivers plain lists
    vacation_digest.deliver(db, user.id, period, output, state["notes"])
    if state["topic_ids"]:
        TopicService(db).mark_topics_digested(user_id=user.id, topic_ids=state["topic_ids"])


VACATION_BUILTINS = (
    BuiltinTrigger(
        key=BUILTIN_VACATION_WATCH,
        name="Vacation urgent check",
        objective=VACATION_WATCH_OBJECTIVE,
        tool_ids=("core", "mail", "memory", "topics", "whatsapp.notify_me"),
        kind=models.TriggerDefinitionKind.MANUAL.value,
        prepare=_prepare_vacation_watch,
        finalize=_finalize_vacation_watch,
    ),
    BuiltinTrigger(
        key=BUILTIN_VACATION_DIGEST,
        name="Vacation digest",
        objective=VACATION_DIGEST_OBJECTIVE,
        tool_ids=("core", "mail", "memory", "topics"),
        kind=models.TriggerDefinitionKind.MANUAL.value,
        prepare=_prepare_vacation_digest,
        finalize=_finalize_vacation_digest,
    ),
)
