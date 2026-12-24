"""Tests for the Year in Review timeline."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from janus import models, security
from janus.main import api
from janus.services.year_review_service import MOMENTS_PER_MONTH, YearReviewError, YearReviewService

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


class _Seed:
    """Creates one user's rows; mail lands in the topics it is given."""

    def __init__(self, db, name: str):
        self.db = db
        self.name = name
        self.user = self.add(models.User(username=name, hashed_password="x", is_admin=False))
        self.account = self.add(models.EmailAccount(user_id=self.user.id, name=name, email=f"{name}@example.test"))

    def add(self, row):
        self.db.add(row)
        self.db.commit()
        return row

    def topic(self, title: str, **values) -> models.TrackedTopic:
        values = {"status": models.TopicStatus.ACTIVE, "first_seen_at": datetime(2026, 1, 5), **values}
        return self.add(models.TrackedTopic(user_id=self.user.id, slug=title.lower(), title=title, **values))

    def mail(self, subject: str, when: datetime, *topics, priority=models.Priority.DIGEST) -> models.EmailRecord:
        record = self.add(
            models.EmailRecord(
                account_id=self.account.id,
                message_id=f"{subject}-{when}",
                subject=subject,
                sender="a@b",
                received_at=when,
                priority=priority,
            )
        )
        for topic in topics:
            self.add(
                models.TopicEvidence(
                    topic_id=topic.id,
                    source_type=models.TopicEvidenceSource.EMAIL,
                    source_id=record.id,
                    evidence_role=models.TopicEvidenceRole.TRIGGER,
                )
            )
        return record

    def task(self, title: str, completed_at: datetime) -> models.PlannerTask:
        return self.add(
            models.PlannerTask(
                user_id=self.user.id, title=title, status=models.TaskStatus.DONE, completed_at=completed_at
            )
        )

    def event(self, title: str, start: datetime, **values) -> models.PlannerEvent:
        return self.add(
            models.PlannerEvent(user_id=self.user.id, title=title, start_time=start, end_time=start, **values)
        )

    def link(self, source_type, source_id: int, **target) -> None:
        self.add(models.PlannerLink(user_id=self.user.id, source_type=source_type, source_id=source_id, **target))

    def review(self, **values):
        return YearReviewService(self.db).review(self.user.id, **{"now": NOW, **values})


def _titles(theme, month: int) -> list[str]:
    return [moment["title"] for moment in theme["months"][month - 1]["moments"]]


def test_subtopics_roll_up_into_their_top_level_theme_and_shared_mail_counts_once(db):
    """Mail of nested topics lands in their top-level theme, once even when two subtopics share it."""
    seed = _Seed(db, "yr-tree")
    house = seed.topic("House", is_group=True)
    roof = seed.topic("Roof", parent_id=house.id)
    garden = seed.topic("Garden", parent_id=house.id)
    travel = seed.topic("Travel")
    seed.mail("Quote", datetime(2026, 3, 2, 9), roof, garden)
    seed.mail("Tiles", datetime(2026, 5, 2, 9), roof)
    seed.mail("Flight", datetime(2026, 7, 1, 9), travel)

    review = seed.review()

    assert [theme["title"] for theme in review["themes"]] == ["House", "Travel"]
    theme = review["themes"][0]
    assert theme["total"] == 2 and [month["count"] for month in theme["months"]] == [0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    assert [(sub["title"], sub["total"]) for sub in theme["subtopics"]] == [("Roof", 2), ("Garden", 1)]
    assert review["totals"]["mail"] == 3 and review["totals"]["new_topics"] == 3  # the group is not a new topic


def test_tasks_and_events_follow_topic_and_mail_links_and_the_rest_comes_last(db):
    """Planner items join a topic directly or through its mail; items without one form the last theme."""
    seed = _Seed(db, "yr-planner")
    roof = seed.topic("Roof")
    mail = seed.mail("Quote", datetime(2026, 3, 2, 9), roof)
    task = seed.task("Sign the offer", datetime(2026, 3, 4, 9))
    seed.link(models.PlannerLinkSource.EMAIL, mail.id, planner_task_id=task.id)
    event = seed.event("Roofer visits", datetime(2026, 4, 1, 9))
    seed.link(models.PlannerLinkSource.TOPIC, roof.id, planner_event_id=event.id)
    for day in range(1, 6):
        seed.task(f"Chore {day}", datetime(2026, 2, day, 9))
    seed.event("New Year's Eve", datetime(2026, 12, 31, 20))  # still ahead

    review = seed.review()

    roof_theme, rest = review["themes"]
    assert (roof_theme["mail"], roof_theme["tasks"], roof_theme["events"]) == (1, 1, 1)
    assert _titles(roof_theme, 3) == ["Quote", "Sign the offer"]
    assert rest["topic_id"] is None and rest["total"] == 5
    assert review["totals"]["tasks_done"] == 6 and review["totals"]["events"] == 1


def test_candidate_and_ignored_topics_and_spam_stay_out(db):
    """Unconfirmed and ignored topics are not themes, and spam never counts."""
    seed = _Seed(db, "yr-hidden")
    seed.mail("Once", datetime(2026, 3, 1), seed.topic("Maybe", status=models.TopicStatus.CANDIDATE))
    ignored = seed.topic("Noise", status=models.TopicStatus.IGNORED)
    seed.mail("Noise", datetime(2026, 3, 1), ignored)
    # A shown topic below an ignored one stands on its own.
    seed.mail("Kept", datetime(2026, 3, 1), seed.topic("Kept", parent_id=ignored.id))
    seed.mail("Prize", datetime(2026, 3, 1), seed.topic("Prize"), priority=models.Priority.SPAM)

    assert [theme["title"] for theme in seed.review()["themes"]] == ["Kept"]


def test_a_busy_month_lists_threads_once_and_prefers_tasks_and_important_mail(db):
    """A crowded month still counts everything but lists only the most telling entries."""
    seed = _Seed(db, "yr-busy")
    roof = seed.topic("Roof")
    for day in range(1, 9):
        seed.mail(f"News {day}", datetime(2026, 3, day), roof)
    seed.mail("Contract", datetime(2026, 3, 10), roof, priority=models.Priority.IMPORTANT)
    seed.mail("AW: Re: Contract", datetime(2026, 3, 11), roof, priority=models.Priority.IMPORTANT)
    task = seed.task("Pay", datetime(2026, 3, 20))
    seed.link(models.PlannerLinkSource.TOPIC, roof.id, planner_task_id=task.id)

    month = seed.review()["themes"][0]["months"][2]

    assert month["count"] == 11 and len(month["moments"]) == MOMENTS_PER_MONTH
    assert [moment["title"] for moment in month["moments"]] == ["News 1", "News 2", "News 3", "Contract", "Pay"]


def test_the_year_follows_the_callers_timezone_but_all_day_events_keep_their_date(db):
    """Days are the caller's calendar days, except that all-day events never move."""
    seed = _Seed(db, "yr-tz")
    roof = seed.topic("Roof")
    seed.mail("Late", datetime(2025, 12, 31, 23, 30), roof)  # already 2026 in Berlin
    seed.event("New Year", datetime(2026, 1, 1), all_day=True)  # 31 December in New York if converted

    berlin = seed.review(year=2026, tz_name="Europe/Berlin")
    assert berlin["themes"][0]["months"][0]["moments"][0]["date"] == "2026-01-01"
    new_york = seed.review(year=2026, tz_name="America/New_York")
    assert [theme["topic_id"] for theme in new_york["themes"]] == [None]
    assert new_york["themes"][0]["months"][0]["moments"][0]["date"] == "2026-01-01"


def test_years_reach_back_to_the_oldest_activity_and_other_users_are_invisible(db):
    """The year picker spans the user's own history, and no other user's rows show up."""
    seed, other = _Seed(db, "yr-own"), _Seed(db, "yr-other")
    seed.mail("Old", datetime(2024, 6, 1), seed.topic("Roof"))
    seed.mail("Junk date", datetime(1970, 1, 1))
    foreign = other.mail("Secret", datetime(2020, 6, 1), other.topic("Theirs"))
    other.mail("Secret now", datetime(2026, 6, 1), other.topic("Theirs too"))
    # A stale link to another user's mail must not pull in their topic.
    task = seed.task("Mine", datetime(2026, 6, 1))
    seed.link(models.PlannerLinkSource.EMAIL, foreign.id, planner_task_id=task.id)

    review = seed.review()

    assert review["available_years"] == [2026, 2025, 2024]
    assert [theme["topic_id"] for theme in review["themes"]] == [None]
    assert review["totals"]["mail"] == 0
    assert seed.review(year=2024)["themes"][0]["title"] == "Roof"


@pytest.mark.parametrize("values", [{"year": 1999}, {"year": 2027}, {"tz_name": "Mars/Olympus"}])
def test_invalid_requests_are_rejected(db, values):
    """Years outside the range and unknown timezones raise instead of being clamped."""
    with pytest.raises(YearReviewError):
        _Seed(db, "yr-invalid").review(**values)


def test_endpoint_requires_login_and_reports_bad_input(db, client):
    """The endpoint needs a login and answers bad input with 422."""
    assert client.get("/api/year-review").status_code == 401
    user = _Seed(db, "yr-api").user
    api.dependency_overrides[security.get_current_user] = lambda: SimpleNamespace(id=user.id)
    try:
        body = client.get("/api/year-review", params={"timezone": "Europe/Berlin"})
        assert body.status_code == 200 and body.json()["themes"] == []
        assert client.get("/api/year-review", params={"year": 1900}).status_code == 422
    finally:
        api.dependency_overrides.pop(security.get_current_user, None)
