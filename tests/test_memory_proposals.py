"""Changes to memory that wait for the user's word: unsure entries and merges (#164, #167)."""

from datetime import timedelta

import pytest
from test_api import auth_client  # noqa: F401 - fixture
from test_memory_learning import _quiet
from test_memory_review import _agent_fact, _conversation, _user, fake_llm  # noqa: F401 - fixture

from janus import models
from janus.services import memory_proposals, memory_review, waiting_list
from janus.services.memory_curation import index_facts
from janus.services.memory_review_summary import ReviewSummary
from janus.services.memory_service import MemoryFactNotFoundError, MemoryService
from janus.time_utils import utcnow

SAID = "Keep it short, and I take no meetings before ten"
PROPOSED = models.AgentMemoryStatus.PROPOSED


@pytest.fixture
def chat(db):
    """A quiet chat in which the user said something that may be a rule or a wish about this piece of work."""
    return _quiet(db, _conversation(db, _user(db), ("user", SAID), ("assistant", "Done.")))


def _learn(db, chat, fake_llm, *entries) -> ReviewSummary:  # noqa: F811
    fake_llm.answers = [{"facts": list(entries)}]
    return memory_review.run_review(db, chat.user_id, None)


def _unsure(summary: str = "Wants short answers.", quote: str = "Keep it short") -> dict:
    return {"kind": "unsure", "summary": summary, "quote": quote}


def _rows(db) -> list[tuple[str, models.AgentMemoryStatus]]:
    return [(row.summary, row.status) for row in db.query(models.AgentMemoryFact).order_by(models.AgentMemoryFact.id)]


def test_what_janus_cannot_tell_from_a_one_off_is_asked_not_stored(db, chat, fake_llm):  # noqa: F811
    """The entry waits with the user's words; no listing, search, tool index or review step treats it as a fact."""
    summary = _learn(
        db, chat, fake_llm, _unsure(), {"kind": "fact", "summary": "No meetings before ten.", "quote": SAID[19:]}
    )

    assert (summary.learned, summary.unsure, summary.ask_rate) == (1, 1, 0.5)
    assert "Asks whether to remember 1 more (50% of what it picked up)" in summary.text()
    assert _rows(db) == [
        ("Wants short answers.", PROPOSED),
        ("No meetings before ten.", models.AgentMemoryStatus.ACTIVE),
    ]
    service = MemoryService(db)
    for listed in (service.list_facts(chat.user_id), service.list_facts(chat.user_id, include_archived=True)):
        assert [fact.summary for fact in listed] == ["No meetings before ten."]
    assert service.list_facts(chat.user_id, query="short") == []
    assert index_facts(db, chat.user_id) == []

    [proposal] = memory_proposals.open_proposals(db, chat.user_id)
    assert (proposal.kind, proposal.fact.evidence_quote, proposal.replaces) == ("fact", "Keep it short", [])
    # The next night's review leaves the question alone: it is neither checked, screened, merged nor promoted.
    fake_llm.answers = []
    memory_review.run_review(db, chat.user_id, None)
    assert _rows(db)[0] == ("Wants short answers.", PROPOSED)


def test_remember_makes_it_the_users_own_fact_and_once_only_drops_it(db, chat, fake_llm):  # noqa: F811
    """The user's yes confirms the fact in their wording; their no deletes the entry."""
    _learn(db, chat, fake_llm, _unsure(), _unsure("Never meets before ten.", "no meetings before ten"))
    first, second = memory_proposals.open_questions(db, chat.user_id)

    kept = memory_proposals.answer(db, chat.user_id, first.id, accept=True, summary="  Likes short   answers ")
    assert (kept.summary, kept.status, kept.verification) == (
        "Likes short answers",
        models.AgentMemoryStatus.ACTIVE,
        "confirmed",
    )
    assert kept.user_confirmed_at is not None and kept.evidence_quote is None and kept.screened_at is not None

    assert memory_proposals.answer(db, chat.user_id, second.id, accept=False) is None
    assert _rows(db) == [("Likes short answers", models.AgentMemoryStatus.ACTIVE)]
    with pytest.raises(MemoryFactNotFoundError):
        memory_proposals.answer(db, chat.user_id, kept.id, accept=True)


def test_a_night_asks_about_few_entries_and_never_twice(db, fake_llm):  # noqa: F811
    """At most ``ASKED_PER_RUN`` questions come from one night, and none for what is known or asked already."""
    user = _user(db)
    words = [f"rule number {index} holds" for index in range(memory_proposals.ASKED_PER_RUN + 2)]
    chat = _quiet(db, _conversation(db, user, ("user", " ".join(words)), ("assistant", "Ok.")))
    MemoryService(db).create_fact(user_id=user.id, summary="Rule 0", user_stated=True)
    entries = [_unsure(f"rule {index}", quote) for index, quote in enumerate(words)]

    summary = _learn(db, chat, fake_llm, *entries[:3], _unsure("Rule 1", words[1]), *entries[3:])

    # "rule 0" is a fact already and "Rule 1" is asked about once; of the other six, five fit into one night.
    assert summary.unsure == memory_proposals.ASKED_PER_RUN
    asked = [row.summary for row in memory_proposals.open_questions(db, user.id)]
    assert asked == [f"rule {index}" for index in range(1, memory_proposals.ASKED_PER_RUN + 1)]


def test_someone_elses_proposal_cannot_be_answered(db, chat, fake_llm):  # noqa: F811
    """A proposal belongs to its owner."""
    _learn(db, chat, fake_llm, _unsure())
    other = _user(db, "bob")
    [question] = memory_proposals.open_questions(db, chat.user_id)
    with pytest.raises(MemoryFactNotFoundError):
        memory_proposals.answer(db, other.id, question.id, accept=True)
    assert memory_proposals.open_proposals(db, other.id) == []


def test_the_question_stands_under_waiting_for_you(db, chat, fake_llm):  # noqa: F811
    """It is listed with the user's words until it is answered."""
    _learn(db, chat, fake_llm, _unsure())
    user = db.get(models.User, chat.user_id)
    [item] = [entry for entry in waiting_list.of(db, user).items if entry.kind == "memory_question"]
    assert (item.title, item.detail, item.open_url) == (
        "Should I remember this? Wants short answers.",
        'You said: "Keep it short"',
        "/memory",
    )
    memory_proposals.answer(db, user.id, item.id, accept=False)
    assert [entry for entry in waiting_list.of(db, user).items if entry.kind == "memory_question"] == []


# --- Merges ---------------------------------------------------------------------------------


@pytest.fixture
def overlapping(db):
    """Two facts Janus wrote that say nearly the same, changed today."""
    user = _user(db)
    conversation = _conversation(db, user, ("user", "Mia swims on Tuesdays"))
    rows = [
        _agent_fact(db, user, conversation, text) for text in ("Mia swims on Tuesdays", "Mia has swimming on Tuesday")
    ]
    for row in rows:
        row.review_due_at = utcnow() + timedelta(days=30)
    db.commit()
    return user, rows


def _propose(db, user, rows, fake_llm) -> models.AgentMemoryFact | None:  # noqa: F811
    fake_llm.compactions = [{"summary": "Mia swims every Tuesday", "source_ids": [row.id for row in rows]}]
    memory_review.run_review(db, user.id, None)
    merges = db.query(models.AgentMemoryFact).filter(models.AgentMemoryFact.proposed_from.is_not(None))
    return merges.filter_by(status=PROPOSED).one_or_none()


def test_the_review_proposes_a_merge_and_changes_nothing(db, overlapping, fake_llm):  # noqa: F811
    """Both facts stay as they are until the user answers; the proposal names them."""
    user, rows = overlapping
    proposed = _propose(db, user, rows, fake_llm)

    assert proposed is not None and memory_proposals.source_ids(proposed) == [row.id for row in rows]
    assert [row.status for row in rows] == [models.AgentMemoryStatus.ACTIVE] * 2
    [proposal] = memory_proposals.open_proposals(db, user.id)
    assert (proposal.kind, [fact.summary for fact in proposal.replaces]) == (
        "merge",
        ["Mia swims on Tuesdays", "Mia has swimming on Tuesday"],
    )
    assert memory_proposals.open_questions(db, user.id) == []
    # While it waits, its facts are not offered to the model again.
    fake_llm.merge_inputs = None
    memory_review.run_review(db, user.id, None)
    assert fake_llm.merge_inputs is None


def test_keep_both_is_remembered(db, overlapping, fake_llm):  # noqa: F811
    """A merge the user turned down is not proposed again for the same facts."""
    user, rows = overlapping
    proposed = _propose(db, user, rows, fake_llm)

    assert memory_proposals.answer(db, user.id, proposed.id, accept=False) is None
    assert proposed.status == models.AgentMemoryStatus.DECLINED
    assert [row.status for row in rows] == [models.AgentMemoryStatus.ACTIVE] * 2
    assert _propose(db, user, rows, fake_llm) is None
    listed = [fact.summary for fact in MemoryService(db).list_facts(user.id, include_archived=True)]
    assert sorted(listed) == ["Mia has swimming on Tuesday", "Mia swims on Tuesdays"]


def test_a_merge_whose_facts_are_gone_is_not_offered_or_applied(db, overlapping, fake_llm):  # noqa: F811
    """After the user deleted one of the facts, nothing is left to merge."""
    user, rows = overlapping
    proposed = _propose(db, user, rows, fake_llm)
    MemoryService(db).delete_fact(user_id=user.id, fact_id=rows[0].id)

    assert memory_proposals.open_proposals(db, user.id) == []
    assert memory_proposals.answer(db, user.id, proposed.id, accept=True) is None
    assert db.get(models.AgentMemoryFact, rows[1].id).status == models.AgentMemoryStatus.ACTIVE


def test_the_api_lists_and_answers_proposals(auth_client, db, fake_llm):  # noqa: F811
    """Both kinds come from one list; the answer returns the fact now remembered, or nothing."""
    user = db.query(models.User).filter(models.User.username == "admin").one()
    conversation = _conversation(db, user, ("user", "Mia swims on Tuesdays"))
    rows = [
        _agent_fact(db, user, conversation, text) for text in ("Mia swims on Tuesdays", "Mia has swimming on Tuesday")
    ]
    for row in rows:
        row.review_due_at = utcnow() + timedelta(days=30)
    memory_proposals.suggest_fact(
        db,
        user_id=user.id,
        summary="Wants short answers.",
        detail=None,
        quote="Keep it short",
        conversation_id=conversation.id,
    )
    db.commit()
    _propose(db, user, rows, fake_llm)

    listed = auth_client.get("/api/memory/proposals").json()
    assert [(entry["kind"], entry["summary"], entry["quote"]) for entry in listed] == [
        ("fact", "Wants short answers.", "Keep it short"),
        ("merge", "Mia swims every Tuesday", None),
    ]
    assert [source["summary"] for source in listed[1]["replaces"]] == [
        "Mia swims on Tuesdays",
        "Mia has swimming on Tuesday",
    ]

    dropped = auth_client.post(f"/api/memory/proposals/{listed[0]['id']}", json={"accept": False})
    merged = auth_client.post(f"/api/memory/proposals/{listed[1]['id']}", json={"accept": True})
    assert (dropped.status_code, dropped.json()) == (200, None)
    assert (merged.json()["summary"], merged.json()["status"]) == ("Mia swims every Tuesday", "active")
    assert auth_client.get("/api/memory/proposals").json() == []
    assert [fact["summary"] for fact in auth_client.get("/api/memory/").json()] == ["Mia swims every Tuesday"]
    assert auth_client.post(f"/api/memory/proposals/{listed[1]['id']}", json={"accept": True}).status_code == 404
