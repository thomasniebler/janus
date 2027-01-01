"""The numbers on the navigation's icons: suggestions of Janus that wait for the user."""

from __future__ import annotations

import pytest

from janus import models
from janus.services import suggestion_counts
from janus.time_utils import utcnow

NOTHING = {"planner": 0, "skills": 0, "character": 0, "wiki": 0, "knowledge": 0}


def _user(db, name: str, *, is_admin: bool = False) -> models.User:
    user = models.User(username=name, hashed_password="x", is_admin=is_admin)
    db.add(user)
    db.commit()
    return user


def _suggest(db, user: models.User) -> None:
    """One open and one settled suggestion of every stored kind."""
    entities = [
        models.KnowledgeEntity(user_id=user.id, entity_type="person", name=name, normalized_name=name, aliases=[])
        for name in ("anna", "anna b", "anna c")
    ]
    page = models.WikiPage(user_id=user.id, slug="house", title="House", subject_type="topic", citations=[])
    db.add_all([*entities, page])
    db.flush()
    event = models.PlannerSuggestionType.EVENT
    applied = models.PlannerSuggestionStatus.APPLIED
    db.add_all(
        [
            models.PlannerSuggestion(user_id=user.id, suggestion_type=event, title="Dentist"),
            models.PlannerSuggestion(user_id=user.id, suggestion_type=event, title="Done", status=applied),
            models.CharacterStateProposal(user_id=user.id, changes={"verbosity": "brief"}, rationale="r"),
            models.CharacterStateProposal(user_id=user.id, changes={}, rationale="r", status="rejected"),
            models.KnowledgeMergeSuggestion(
                user_id=user.id, entity_id=entities[0].id, duplicate_id=entities[1].id, reason="same name"
            ),
            models.KnowledgeMergeSuggestion(
                user_id=user.id,
                entity_id=entities[0].id,
                duplicate_id=entities[2].id,
                reason="same name",
                status="rejected",
            ),
            *(
                models.WikiPageRevision(
                    page_id=page.id,
                    user_id=user.id,
                    body="b",
                    citations=[],
                    author="agent",
                    kind=kind,
                    status=status,
                )
                for kind, status in (("proposed", "pending"), ("proposed", "dismissed"), ("published", None))
            ),
        ]
    )
    db.commit()


def test_only_what_still_waits_for_this_user_is_counted(db):
    """Settled suggestions and those of another user are not on the badge."""
    owner, other = _user(db, "owner"), _user(db, "other")
    _suggest(db, owner)

    assert suggestion_counts.counts(db, owner) == NOTHING | {"planner": 1, "character": 1, "wiki": 1, "knowledge": 1}
    assert suggestion_counts.counts(db, other) == NOTHING


@pytest.mark.parametrize(("is_admin", "expected"), [(True, 2), (False, 0)])
def test_suggested_skills_count_only_for_who_may_change_skills(db, is_admin, expected):
    """The skills page shows its suggestions to admins only, so a badge for others would lead nowhere."""
    user = _user(db, "u", is_admin=is_admin)
    for _ in range(2):
        db.add(models.SkillSuggestion(user_id=user.id, goal="g", message_ids=[], chats=5, last_asked_at=utcnow()))
    db.commit()
    assert suggestion_counts.counts(db, user)["skills"] == expected


def test_the_endpoint_needs_a_login(client):
    """The counts are the signed-in user's."""
    assert client.get("/api/suggestions/counts").status_code == 401
