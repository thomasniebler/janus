"""Year in Review: one user's year as a timeline grouped by topic.

Everything is computed on request from rows Janus already keeps; no model is called and nothing is
stored. A *theme* is a top-level topic together with the topics filed under it. Its timeline holds:

- mail recorded as evidence for one of its topics, dated by when the mail arrived;
- finished planner tasks and past planner events linked to one of its topics, directly or through
  the mail they came from.

Finished tasks and past events without a topic form one last theme without a title. Candidate topics
(seen once, not confirmed) and ignored topics are left out. Days are calendar days in the caller's
timezone; an all-day event keeps its stored date.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select

from janus import models, time_utils
from janus.services.base import BaseService

#: Oldest year on offer; older dates are junk mail headers rather than history.
FIRST_YEAR = 2000
#: Moments listed per theme and month; ``count`` still covers all of them.
MOMENTS_PER_MONTH = 5

_HIDDEN_STATUSES = (models.TopicStatus.CANDIDATE, models.TopicStatus.IGNORED)
_HIDDEN_PRIORITIES = (models.Priority.SPAM, models.Priority.IGNORE)
#: Reply and forward prefixes, so one mail thread is one moment per month.
_REPLY_PREFIX = re.compile(r"^\s*(?:(?:re|aw|fwd?|wg)\s*:\s*)+", re.IGNORECASE)


class YearReviewError(ValueError):
    """An invalid review request (surfaced as 422)."""


@dataclass(frozen=True)
class _Moment:
    """One dated entry on a theme's timeline."""

    kind: str
    source_id: int
    day: date
    title: str
    important: bool = False

    @property
    def rank(self) -> int:
        """What to list first when a month has too many moments: your own doing, then important mail."""
        return 0 if self.kind != "mail" else 1 if self.important else 2


@dataclass
class _Theme:
    """A top-level topic (``None``: no topic) with the moments of every topic below it."""

    topic: models.TrackedTopic | None
    moments: set[_Moment] = field(default_factory=set)
    per_topic: dict[models.TrackedTopic, set[_Moment]] = field(default_factory=lambda: defaultdict(set))


def _zone(tz_name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo((tz_name or "UTC").strip() or "UTC")
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise YearReviewError(f"unknown timezone: {tz_name}") from error


class YearReviewService(BaseService):
    """Builds the Year in Review of one user."""

    def review(
        self, user_id: int, *, year: int | None = None, tz_name: str | None = None, now: datetime | None = None
    ) -> dict[str, Any]:
        """Return the totals and the topic timeline of ``year`` (default: the current one), up to today."""
        window = self.window(year, tz_name, now)
        topics = {
            topic.id: topic
            for topic in self.db.scalars(select(models.TrackedTopic).where(models.TrackedTopic.user_id == user_id))
        }
        themes = self._themes(user_id, topics, window)
        return {
            "year": window.first.year,
            "timezone": window.zone.key,
            "available_years": self._available_years(user_id, window.zone, self.window(None, tz_name, now).last.year),
            "totals": self._totals(user_id, window, topics.values()),
            "themes": [self._serialize_theme(theme) for theme in themes],
        }

    @staticmethod
    def window(year: int | None, tz_name: str | None, now: datetime | None = None) -> YearWindow:
        """The days of ``year`` up to today; raises :class:`YearReviewError` for a year or timezone that is off."""
        zone = _zone(tz_name)
        today = (now or time_utils.utcnow()).astimezone(zone).date()
        year = today.year if year is None else year
        if not FIRST_YEAR <= year <= today.year:
            raise YearReviewError(f"year must be between {FIRST_YEAR} and {today.year}")
        return YearWindow(zone, date(year, 1, 1), min(date(year, 12, 31), today))

    def active_days(self, user_id: int, window: YearWindow) -> dict[str, Counter[date]]:
        """All mail received, finished tasks and events per local day: what the totals count, by kind."""
        email = models.EmailRecord
        received = self.db.scalars(
            select(email.received_at)
            .join(models.EmailAccount, models.EmailAccount.id == email.account_id)
            .where(
                models.EmailAccount.user_id == user_id,
                email.received_at >= window.start,
                email.received_at < window.end,
            )
        )
        mail = Counter(window.day_of(value) for value in received)
        days: dict[str, Counter[date]] = {"mail": mail, "task": Counter(), "event": Counter()}
        for moment in self._planner_moments(user_id, window):
            days[moment.kind][moment.day] += 1
        return days

    # --- Timeline ----------------------------------------------------------------

    def _themes(self, user_id: int, topics: dict[int, models.TrackedTopic], window: YearWindow) -> list[_Theme]:
        shown = {topic_id for topic_id, topic in topics.items() if topic.status not in _HIDDEN_STATUSES}
        themes: dict[int | None, _Theme] = {}

        def add(topic_id: int | None, moment: _Moment) -> None:
            root = None if topic_id is None else self._root(topics, shown, topic_id)
            theme = themes.setdefault(root, _Theme(topics[root] if root is not None else None))
            theme.moments.add(moment)
            if topic_id is not None and topic_id != root:
                theme.per_topic[topics[topic_id]].add(moment)

        for topic_id, moment in self._mail_moments(user_id, window):
            if topic_id in shown:
                add(topic_id, moment)
        linked = self._planner_topics(user_id)
        for moment in self._planner_moments(user_id, window):
            for topic_id in linked[(moment.kind, moment.source_id)] & shown or {None}:
                add(topic_id, moment)

        # Busiest theme first; what belongs to no topic always comes last.
        return sorted(
            themes.values(),
            key=lambda theme: (theme.topic is None, -len(theme.moments), theme.topic.title if theme.topic else ""),
        )

    @staticmethod
    def _root(topics: dict[int, models.TrackedTopic], shown: set[int], topic_id: int) -> int:
        """The highest shown topic above ``topic_id``; a hidden parent ends the walk, as does a corrupt loop."""
        seen = {topic_id}
        parent = topics[topic_id].parent_id
        while parent in shown and parent not in seen:
            topic_id = parent
            seen.add(topic_id)
            parent = topics[topic_id].parent_id
        return topic_id

    def _mail_moments(self, user_id: int, window: YearWindow) -> Iterable[tuple[int, _Moment]]:
        email, evidence = models.EmailRecord, models.TopicEvidence
        rows = self.db.execute(
            select(evidence.topic_id, email.id, email.received_at, email.subject, email.priority)
            .join(models.TrackedTopic, models.TrackedTopic.id == evidence.topic_id)
            .join(email, email.id == evidence.source_id)
            .join(models.EmailAccount, models.EmailAccount.id == email.account_id)
            .where(
                evidence.source_type == models.TopicEvidenceSource.EMAIL,
                models.TrackedTopic.user_id == user_id,
                models.EmailAccount.user_id == user_id,
                email.priority.not_in(_HIDDEN_PRIORITIES),
                email.received_at >= window.start,
                email.received_at < window.end,
            )
        )
        for topic_id, email_id, received_at, subject, priority in rows:
            important = priority == models.Priority.IMPORTANT
            yield topic_id, _Moment("mail", email_id, window.day_of(received_at), subject or "", important)

    def _planner_moments(self, user_id: int, window: YearWindow) -> Iterable[_Moment]:
        task, event = models.PlannerTask, models.PlannerEvent
        for task_id, completed_at, title in self.db.execute(
            select(task.id, task.completed_at, task.title).where(
                task.user_id == user_id,
                task.status == models.TaskStatus.DONE,
                task.completed_at >= window.start,
                task.completed_at < window.end,
            )
        ):
            yield _Moment("task", task_id, window.day_of(completed_at), title)
        # An all-day event's date does not follow the timezone, so load a day more on each side.
        for event_id, start_time, all_day, title in self.db.execute(
            select(event.id, event.start_time, event.all_day, event.title).where(
                event.user_id == user_id,
                event.start_time >= window.start - timedelta(days=1),
                event.start_time < window.end + timedelta(days=1),
            )
        ):
            day = start_time.date() if all_day else window.day_of(start_time)
            if window.first <= day <= window.last:
                yield _Moment("event", event_id, day, title)

    def _planner_topics(self, user_id: int) -> dict[tuple[str, int], set[int]]:
        """Topics of each planner item, from its links to a topic or to mail that is evidence for one."""
        link, evidence = models.PlannerLink, models.TopicEvidence
        direct = select(link.planner_task_id, link.planner_event_id, link.source_id).where(
            link.user_id == user_id, link.source_type == models.PlannerLinkSource.TOPIC, link.source_id.is_not(None)
        )
        through_mail = (
            select(link.planner_task_id, link.planner_event_id, evidence.topic_id)
            .join(evidence, evidence.source_id == link.source_id)
            .where(
                link.user_id == user_id,
                link.source_type == models.PlannerLinkSource.EMAIL,
                evidence.source_type == models.TopicEvidenceSource.EMAIL,
            )
        )
        topics: dict[tuple[str, int], set[int]] = defaultdict(set)
        for query in (direct, through_mail):
            for task_id, event_id, topic_id in self.db.execute(query):
                if task_id is not None:
                    topics[("task", task_id)].add(topic_id)
                if event_id is not None:
                    topics[("event", event_id)].add(topic_id)
        return topics

    @staticmethod
    def _serialize_theme(theme: _Theme) -> dict[str, Any]:
        by_month: dict[int, list[_Moment]] = defaultdict(list)
        for moment in theme.moments:
            by_month[moment.day.month].append(moment)
        kinds = Counter(moment.kind for moment in theme.moments)
        return {
            "topic_id": theme.topic.id if theme.topic else None,
            "title": theme.topic.title if theme.topic else None,
            "summary": theme.topic.summary if theme.topic else None,
            "status": theme.topic.status.value if theme.topic else None,
            "total": len(theme.moments),
            "mail": kinds["mail"],
            "tasks": kinds["task"],
            "events": kinds["event"],
            "subtopics": [
                {"topic_id": topic.id, "title": topic.title, "total": len(moments)}
                for topic, moments in sorted(
                    theme.per_topic.items(), key=lambda item: (-len(item[1]), item[0].title, item[0].id)
                )
            ],
            "months": [
                {"month": month, "count": len(by_month[month]), "moments": _highlights(by_month[month])}
                for month in range(1, 13)
            ],
        }

    # --- Totals ------------------------------------------------------------------

    def _totals(self, user_id: int, window: YearWindow, topics: Iterable[models.TrackedTopic]) -> dict[str, int]:
        email, conversation, fact = models.EmailRecord, models.Conversation, models.AgentMemoryFact
        priorities = dict(
            self.db.execute(
                select(email.priority, func.count())
                .join(models.EmailAccount, models.EmailAccount.id == email.account_id)
                .where(
                    models.EmailAccount.user_id == user_id,
                    email.received_at >= window.start,
                    email.received_at < window.end,
                )
                .group_by(email.priority)
            ).all()
        )
        planner = Counter(moment.kind for moment in self._planner_moments(user_id, window))

        def created(model: type, *conditions: Any) -> int:
            return int(
                self.db.scalar(
                    select(func.count())
                    .select_from(model)
                    .where(
                        model.user_id == user_id,
                        model.created_at >= window.start,
                        model.created_at < window.end,
                        *conditions,
                    )
                )
                or 0
            )

        return {
            "mail": sum(priorities.values()),
            "important_mail": priorities.get(models.Priority.IMPORTANT, 0),
            "tasks_done": planner["task"],
            "events": planner["event"],
            "conversations": created(conversation, conversation.origin == models.ConversationOrigin.USER.value),
            "new_facts": created(fact, fact.source != models.AgentMemorySource.COMPACTION),
            "new_topics": sum(
                1
                for topic in topics
                if topic.status not in _HIDDEN_STATUSES
                and not topic.is_group
                and window.start <= time_utils.to_naive_utc(topic.first_seen_at) < window.end
            ),
        }

    def _available_years(self, user_id: int, zone: ZoneInfo, current: int) -> list[int]:
        """Years from the user's oldest mail, finished task, event, chat or memory fact to now, newest first."""
        email, task, event = models.EmailRecord, models.PlannerTask, models.PlannerEvent
        floor = datetime(FIRST_YEAR, 1, 2)
        oldest = [
            self.db.scalar(
                select(func.min(email.received_at))
                .join(models.EmailAccount, models.EmailAccount.id == email.account_id)
                .where(models.EmailAccount.user_id == user_id, email.received_at >= floor)
            )
        ]
        for owner, column in (
            (task.user_id, task.completed_at),
            (event.user_id, event.start_time),
            (models.Conversation.user_id, models.Conversation.created_at),
            (models.AgentMemoryFact.user_id, models.AgentMemoryFact.created_at),
        ):
            oldest.append(self.db.scalar(select(func.min(column)).where(owner == user_id, column >= floor)))
        years = [value.replace(tzinfo=UTC).astimezone(zone).year for value in oldest if value is not None]
        return list(range(current, min([current, *years]) - 1, -1))


@dataclass(frozen=True)
class YearWindow:
    """The reviewed days, both included, with their bounds as the naive UTC the database stores."""

    zone: ZoneInfo
    first: date
    last: date

    def _midnight(self, day: date) -> datetime:
        return datetime.combine(day, time.min, tzinfo=self.zone).astimezone(UTC).replace(tzinfo=None)

    @property
    def start(self) -> datetime:
        """The first moment of the window."""
        return self._midnight(self.first)

    @property
    def end(self) -> datetime:
        """The first moment after the window."""
        return self._midnight(self.last + timedelta(days=1))

    def day_of(self, value: datetime) -> date:
        """The local calendar day of a stored (naive UTC) timestamp."""
        return value.replace(tzinfo=UTC).astimezone(self.zone).date()


def _highlights(moments: list[_Moment]) -> list[dict[str, Any]]:
    """The month's most telling moments in date order; a mail thread is listed once, by its first mail."""
    threads: dict[tuple[str, str], _Moment] = {}
    for moment in sorted(moments, key=lambda item: (item.rank, item.day, item.source_id)):
        title = _REPLY_PREFIX.sub("", moment.title).strip() if moment.kind == "mail" else str(moment.source_id)
        threads.setdefault((moment.kind, title.casefold()), moment)
    listed = list(threads.values())[:MOMENTS_PER_MONTH]
    return [
        {
            "kind": moment.kind,
            "date": moment.day.isoformat(),
            "title": _REPLY_PREFIX.sub("", moment.title).strip() if moment.kind == "mail" else moment.title,
            "important": moment.important,
        }
        for moment in sorted(listed, key=lambda item: (item.day, item.kind, item.source_id))
    ]
