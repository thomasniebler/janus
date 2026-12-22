"""What the two vacation triggers read and deliver: the urgent check's batch and the digest on return.

Both build their context from the same :class:`Entry` list. An entry whose text looks like a prompt injection
never reaches either model run: one such mail in a batch would otherwise block the WhatsApp alert for every
other mail in it. These entries are named (sender only) below the digest instead.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services import vacation_service
from janus.services.conversation_service import (
    ConversationService,
    JanusConversationError,
    refuse_external_references,
)
from janus.services.inbox_service import clean_text
from janus.services.topic_service import TopicService

#: Entries of one urgent check; the rest follows in the next one.
WATCH_BATCH = 40
#: New mail waits this long for the mail trigger to classify it, so spam is not judged for urgency.
CLASSIFY_GRACE = timedelta(minutes=30)
#: Size of the digest's context, and of the digest itself.
DIGEST_CONTEXT_CHARS = 60_000
DIGEST_MESSAGE_CHARS = 16_000
WATCH_TEXT_CHARS = 600
IMPORTANT_TEXT_CHARS = 500
OTHER_TEXT_CHARS = 160
PLAIN_ENTRIES_PER_GROUP = 10

_NO_TOPIC = "Other"
_SOURCE_LABELS = {
    "mail": "Mail",
    vacation_service.SOURCE_TEAMS: "Teams",
    vacation_service.SOURCE_CALENDAR: "Calendar",
    vacation_service.SOURCE_JANUS: "Janus",
}


@dataclass(frozen=True)
class Entry:
    """One held thing, ready to be rendered."""

    source: str
    occurred_at: datetime
    sender: str
    title: str
    text: str
    vip: bool = False
    #: 0 is shown first and with the most text.
    rank: int = 2
    topics: tuple[str, ...] = ()
    topic_ids: tuple[int, ...] = ()

    def suspicious(self) -> bool:
        """Whether the entry's own text looks like a prompt injection."""
        return prompt_injection.scan_text("\n".join((self.sender, self.title, self.text))).suspected

    def render(self, text_chars: int) -> str:
        """One entry as escaped text for a prompt."""
        marks = [_SOURCE_LABELS[self.source], f"{self.occurred_at:%Y-%m-%d %H:%M} UTC"]
        if self.vip:
            marks.append("VIP")
        if self.rank == 0 and self.source == "mail":
            marks.append("important")
        if self.topics:
            marks.append("topic: " + ", ".join(clean_text(topic, 80) for topic in self.topics))
        head = " | ".join((*marks, clean_text(self.sender, 120), clean_text(self.title, 200)))
        body = clean_text(self.text, text_chars)
        return html.escape(f"- {head}" + (f"\n  {body}" if body else ""), quote=False)


# --- Reading what was held ----------------------------------------------------------


def _mail_query(db: Session, user_id: int, period: models.VacationPeriod):
    return (
        db.query(models.EmailRecord)
        .join(models.EmailAccount, models.EmailAccount.id == models.EmailRecord.account_id)
        .filter(
            models.EmailAccount.user_id == user_id,
            models.EmailRecord.received_at >= period.starts_at,
            models.EmailRecord.received_at < period.ends_at,
        )
    )


_LOW_PRIORITIES = (models.Priority.IGNORE, models.Priority.SPAM)


def _mail_entry(email: models.EmailRecord, vips: tuple[str, ...], topics: Iterable[dict] = ()) -> Entry:
    vip = vacation_service.is_vip(email.sender, vips)
    topics = list(topics)
    return Entry(
        source="mail",
        occurred_at=email.received_at,
        sender=email.sender or "unknown sender",
        title=email.subject or "(no subject)",
        text=email.snippet or email.body or "",
        vip=vip,
        rank=0 if vip or email.priority == models.Priority.IMPORTANT else 2,
        topics=tuple(str(topic["title"]) for topic in topics),
        topic_ids=tuple(int(topic["id"]) for topic in topics),
    )


def _item_entry(item: models.VacationItem, vips: tuple[str, ...]) -> Entry:
    vip = item.source == vacation_service.SOURCE_TEAMS and vacation_service.is_vip(item.sender, vips)
    return Entry(
        source=item.source,
        occurred_at=item.occurred_at,
        sender=item.sender or "",
        title=item.origin or "",
        text=item.text,
        vip=vip,
        rank=0 if vip or item.source == vacation_service.SOURCE_JANUS else 1,
    )


def _items(db: Session, period: models.VacationPeriod, *sources: str) -> list[models.VacationItem]:
    return (
        db.query(models.VacationItem)
        .filter(models.VacationItem.period_id == period.id, models.VacationItem.source.in_(sources))
        .order_by(models.VacationItem.id)
        .all()
    )


_HELD_SOURCES = (
    vacation_service.SOURCE_TEAMS,
    vacation_service.SOURCE_CALENDAR,
    vacation_service.SOURCE_JANUS,
)


def held_counts(db: Session, user_id: int, period: models.VacationPeriod) -> dict[str, int]:
    """How much is held so far, by source; ignored mail and spam are left out."""
    counts = dict.fromkeys(("mail", *_HELD_SOURCES), 0)
    counts["mail"] = (
        _mail_query(db, user_id, period).filter(models.EmailRecord.priority.not_in(_LOW_PRIORITIES)).count()
    )
    for item in _items(db, period, *_HELD_SOURCES):
        counts[item.source] += 1
    return counts


# --- Urgent check -------------------------------------------------------------------


@dataclass(frozen=True)
class WatchBatch:
    """What the next urgent check judges, and how far the period is judged once it is done."""

    entries: list[Entry]
    email_id: int
    item_id: int


def watch_batch(db: Session, user_id: int, period: models.VacationPeriod, now: datetime) -> WatchBatch:
    """Return the unjudged entries, oldest first. Mail still being classified, and what follows it, waits."""
    from janus.processor import PENDING_TRIGGER_PROCESSING_REASON

    vips = vacation_service.vip_tokens(db, user_id)
    entries: list[Entry] = []
    email_id = period.watched_email_id
    emails = (
        _mail_query(db, user_id, period)
        .filter(models.EmailRecord.id > email_id)
        .order_by(models.EmailRecord.id)
        .limit(WATCH_BATCH)
    )
    for email in emails:
        if email.reasoning == PENDING_TRIGGER_PROCESSING_REASON and now - email.received_at < CLASSIFY_GRACE:
            break
        email_id = email.id
        entry = _mail_entry(email, vips)
        if email.priority not in _LOW_PRIORITIES or entry.vip:
            entries.append(entry)
    item_id = period.watched_item_id
    items = [item for item in _items(db, period, *_HELD_SOURCES) if item.id > item_id][:WATCH_BATCH]
    for item in items:
        item_id = item.id
        entries.append(_item_entry(item, vips))
    return WatchBatch([entry for entry in entries if not entry.suspicious()], email_id, item_id)


def watch_context(db: Session, period: models.VacationPeriod, batch: WatchBatch) -> str:
    """The urgent check's context: when the owner is back, what they were told already, and the new entries."""
    told = [clean_text(item.text, 600) for item in _items(db, period, vacation_service.SOURCE_ALERT)]
    lines = [f"I am away until {period.end_date.isoformat()} (last day, {period.timezone})."]
    if told:
        lines.append(
            prompt_injection.prepared_context_block(
                "urgent alerts I already received", "\n".join(f"- {html.escape(text, quote=False)}" for text in told)
            )
        )
    lines.append(
        prompt_injection.prepared_context_block(
            "new messages and changes", "\n".join(entry.render(WATCH_TEXT_CHARS) for entry in batch.entries)
        )
    )
    return "\n\n".join(lines)


# --- Digest ---------------------------------------------------------------------------


@dataclass
class DigestInput:
    """Everything one digest is made from. ``notes`` are written by code and stand below the model's text."""

    entries: list[Entry] = field(default_factory=list)
    alerts: list[models.VacationItem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def topic_ids(self) -> list[int]:
        """The tracked topics that appear in the digest."""
        return sorted({topic_id for entry in self.entries for topic_id in entry.topic_ids})


def _names(entries: list[Entry]) -> str:
    counts = Counter(plain(entry.sender, 80) or "unknown sender" for entry in entries)
    listed = [f"{name} ({count})" if count > 1 else name for name, count in counts.most_common(10)]
    return ", ".join(listed) + (" and others" if len(counts) > 10 else "")


def _janus_activity(db: Session, user_id: int, period: models.VacationPeriod) -> list[Entry]:
    """The latest answer of each of the owner's own automations, and what waits for them in Janus."""
    within = (period.starts_at, period.ends_at)
    latest: dict[int, models.RuntimeTrigger] = {}
    runs = (
        db.query(models.RuntimeTrigger)
        .join(models.TriggerDefinition, models.TriggerDefinition.id == models.RuntimeTrigger.definition_id)
        .filter(
            models.RuntimeTrigger.user_id == user_id,
            models.TriggerDefinition.builtin_key.is_(None),
            models.RuntimeTrigger.status == models.RuntimeTriggerStatus.COMPLETED.value,
            models.RuntimeTrigger.completed_at.between(*within),
        )
        .order_by(models.RuntimeTrigger.completed_at)
    )
    for run in runs:
        latest[run.definition_id] = run
    entries = [
        Entry("janus", run.completed_at, "automation result", run.definition_name or "Automation", run.output or "")
        for run in latest.values()
    ]
    conversations = db.query(models.Conversation).filter(
        models.Conversation.user_id == user_id,
        models.Conversation.origin == models.ConversationOrigin.JANUS.value,
        models.Conversation.unread.is_(True),
        models.Conversation.created_at.between(*within),
    )
    entries.extend(
        Entry(
            "janus",
            conversation.created_at,
            "conversation Janus started",
            conversation.title or "Conversation",
            conversation.messages[0].content if conversation.messages else "",
            rank=0,
        )
        for conversation in conversations
    )
    return entries


def digest_input(db: Session, user_id: int, period: models.VacationPeriod) -> DigestInput:
    """Collect the whole period: entries most relevant first, and the notes about what is not summarized."""
    vips = vacation_service.vip_tokens(db, user_id)
    emails = _mail_query(db, user_id, period).order_by(models.EmailRecord.received_at).all()
    badges = TopicService(db).list_topic_badges_for_source_ids(
        user_id=user_id,
        source_type=models.TopicEvidenceSource.EMAIL,
        source_ids=[email.id for email in emails],
    )
    result = DigestInput(alerts=_items(db, period, vacation_service.SOURCE_ALERT))
    ignored = 0
    entries: list[Entry] = []
    for email in emails:
        entry = _mail_entry(email, vips, badges.get(email.id, ()))
        if email.priority in _LOW_PRIORITIES and not entry.vip:
            ignored += 1
        else:
            entries.append(entry)
    entries.extend(_item_entry(item, vips) for item in _items(db, period, *_HELD_SOURCES))
    entries.extend(_janus_activity(db, user_id, period))

    suspicious = [entry for entry in entries if entry.suspicious()]
    flagged = {id(entry) for entry in suspicious}
    result.entries = sorted(
        (entry for entry in entries if id(entry) not in flagged), key=lambda entry: (entry.rank, entry.occurred_at)
    )
    if suspicious:
        result.notes.append(
            f"{len(suspicious)} item(s) looked like a prompt injection and were left out: {_names(suspicious)}."
        )
    unsent = [plain(item.text, 600) for item in result.alerts if item.sent_at is None]
    if unsent:
        result.notes.append(f"Urgent, but WhatsApp could not deliver it: {' / '.join(unsent)}")
    if ignored:
        result.notes.append(f"{ignored} mail(s) were classified as spam or not worth reading.")
    waiting = (
        db.query(models.PlannerSuggestion)
        .filter(
            models.PlannerSuggestion.user_id == user_id,
            models.PlannerSuggestion.status == models.PlannerSuggestionStatus.PENDING,
            models.PlannerSuggestion.created_at.between(period.starts_at, period.ends_at),
        )
        .count()
    )
    if waiting:
        result.notes.append(f"{waiting} planner suggestion(s) wait for your review in [Planner](/planner).")
    for name, error in (("Teams", period.teams_error), ("The calendar", period.calendar_error)):
        if error:
            result.notes.append(f"{name} could not be read at the end of your vacation, so changes may be missing.")
    return result


def digest_context(data: DigestInput) -> str:
    """The digest run's context. What does not fit is counted in ``data.notes``, never dropped silently."""
    lines: list[str] = []
    size = 0
    left_out: list[Entry] = []
    for entry in data.entries:
        line = entry.render(IMPORTANT_TEXT_CHARS if entry.rank < 2 else OTHER_TEXT_CHARS)
        if left_out or size + len(line) > DIGEST_CONTEXT_CHARS:
            left_out.append(entry)
            continue
        lines.append(line)
        size += len(line) + 1
    if left_out:
        data.notes.append(f"{len(left_out)} less important item(s) did not fit, mostly from: {_names(left_out)}.")
    parts = []
    if data.alerts:
        alerts = "\n".join(
            f"- {'' if item.sent_at else '(never delivered) '}{html.escape(clean_text(item.text, 600), quote=False)}"
            for item in data.alerts
        )
        parts.append(prompt_injection.prepared_context_block("urgent alerts of the vacation", alerts))
    parts.append(prompt_injection.prepared_context_block(f"held items ({len(lines)})", "\n".join(lines)))
    return "\n\n".join(parts)


_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://\S*|\bwww\.\S*|\b(?:https?|data|javascript|mailto|ftp|file):\S*", re.I)
_MARKUP = str.maketrans({char: " " for char in "<>[]`*_\\|#"})


def plain(text: str, limit: int) -> str:
    """Outside text for a place Markdown is rendered: no links, no markup, one line."""
    return clean_text(_URL.sub("(link)", html.unescape(text or "")).replace("//", "/ /").translate(_MARKUP), limit)


def plain_digest(data: DigestInput) -> str:
    """The digest without a model: the held items as lists, grouped by tracked topic, chat, or source."""
    groups: dict[str, list[Entry]] = {}
    for entry in data.entries:
        if entry.topics:
            name = entry.topics[0]
        elif entry.source == "mail":
            name = f"{_NO_TOPIC} mail"
        elif entry.source == vacation_service.SOURCE_TEAMS:
            name = f"Teams: {entry.title}"
        else:
            name = _SOURCE_LABELS[entry.source]
        groups.setdefault(name, []).append(entry)
    parts = []
    for name, entries in groups.items():
        lines = [f"## {plain(name, 100)}"]
        for entry in entries[:PLAIN_ENTRIES_PER_GROUP]:
            subject = entry.text if entry.source in _HELD_SOURCES else entry.title
            sender = f"{plain(entry.sender, 80)}: " if entry.sender else ""
            lines.append(f"- {entry.occurred_at:%b %d} {sender}{plain(subject, 160)}")
        if len(entries) > PLAIN_ENTRIES_PER_GROUP:
            lines.append(f"- and {len(entries) - PLAIN_ENTRIES_PER_GROUP} more")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _passes(text: str) -> bool:
    try:
        refuse_external_references(text)
    except JanusConversationError:
        return False
    return True


def _without_links(text: str) -> str:
    """A model's Markdown with every link to another site and every image taken out."""
    text = _URL.sub("(link removed)", text).replace("![", "[")
    text = re.sub(r"<([^<>\s]+@[^<>\s]+)>", r"(\1)", text)
    if _passes(text):
        return text
    kept = "\n".join(line for line in text.splitlines() if _passes(line))
    return kept if _passes(kept) else plain(kept, DIGEST_MESSAGE_CHARS)


def deliver(db: Session, user_id: int, period: models.VacationPeriod, body: str, notes: list[str]) -> int:
    """Open the digest as a conversation and close the period; return the conversation's id."""
    footer = "\n".join(f"- {note}" for note in notes)
    footer = f"\n\n---\n{footer}" if footer else ""
    text = _without_links(body.strip())
    room = DIGEST_MESSAGE_CHARS - len(footer)
    if len(text) > room:
        text = text[: room - 2].rstrip() + " …"
    conversation = ConversationService(db).start_vacation_digest(
        user_id,
        title=f"Vacation digest, {period.start_date:%b %d} to {period.end_date:%b %d}",
        message=text + footer,
    )
    now = vacation_service.naive_now()
    period.status = vacation_service.DELIVERED
    period.delivered_at = now
    period.digest_conversation_id = conversation.id
    period.calendar_snapshot = None
    preference = (
        db.query(models.NotificationPreference).filter(models.NotificationPreference.user_id == user_id).first()
    )
    if preference is not None:
        # The afternoon digest continues after the vacation instead of repeating its last day.
        last = preference.last_daily_digest_at
        preference.last_daily_digest_at = max(last, period.ends_at) if last else period.ends_at
    db.commit()
    return conversation.id


def deliver_plain(db: Session, user_id: int, period: models.VacationPeriod) -> int:
    """Deliver the digest without a model."""
    data = digest_input(db, user_id, period)
    if not data.entries:
        return deliver(db, user_id, period, EMPTY_DIGEST, data.notes)
    data.notes.insert(0, "Janus could not write a summary, so these are the held items as they came in.")
    return deliver(db, user_id, period, plain_digest(data), data.notes)


EMPTY_DIGEST = "Welcome back. Nothing needed your attention while you were away."
