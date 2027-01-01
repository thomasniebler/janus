"""The memory review archives stored facts that are no facts about someone or something."""

import pytest
from test_memory_review import _user, fake_llm  # noqa: F401 - fixture

from janus import models
from janus.agent_toolboxes.memory import build_memory_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.services import memory_review, memory_screening
from janus.services.memory_service import MemoryService

ARCHIVED, ACTIVE = models.AgentMemoryStatus.ARCHIVED, models.AgentMemoryStatus.ACTIVE
AGENT, USER = models.AgentMemorySource.AGENT, models.AgentMemorySource.USER


@pytest.fixture
def user(db):
    """A user without any facts."""
    return _user(db)


def _fact(db, user, summary="The user wants a topic created.", source=AGENT, **values):
    fact = MemoryService(db).create_fact(user_id=user.id, summary=summary, source=source)
    for name, value in values.items():
        setattr(fact, name, value)
    db.commit()
    return fact


def _all_one_offs(prompts):
    def ask(prompt):
        prompts.append(prompt)
        return {"labels": {str(i): "one-off" for i in range(1, 500)}}

    return ask


def _run(db, user, ask):
    return memory_screening.screen_facts(db, user.id, lambda _prompt: True, ask)


def test_the_review_archives_an_old_one_off_and_reads_each_fact_once(db, user, fake_llm):  # noqa: F811
    """A confirmed, promoted one-off is archived; the fact beside it stays; the next night asks nothing."""
    one_off = _fact(db, user, verification="confirmed", evidence_quote="create a topic", promoted=True)
    fact = _fact(db, user, "Is vegetarian.")
    before = fact.updated_at
    fake_llm.one_offs = [one_off.id]
    summary = memory_review.run_review(db, user.id, None)

    assert summary.one_offs == 1 and "Archived 1 entries that are no facts" in summary.text()
    assert (one_off.status, one_off.verification, one_off.promoted) == (ARCHIVED, "one-off", False)
    assert (fact.status, fact.updated_at) == (ACTIVE, before)
    assert len(fake_llm.screened) == 1
    memory_review.run_review(db, user.id, None)
    assert len(fake_llm.screened) == 1


def test_an_edit_by_janus_is_read_again(db, user, fake_llm):  # noqa: F811
    """A fact Janus rewrites into a one-off is found the next night."""
    fact = _fact(db, user, "Is vegetarian.")
    memory_review.run_review(db, user.id, None)
    MemoryService(db).update_fact(user_id=user.id, fact_id=fact.id, summary="Wants a recipe looked up.")
    fake_llm.one_offs = [fact.id]
    memory_review.run_review(db, user.id, None)
    db.refresh(fact)
    assert fact.status == ARCHIVED


def test_the_users_own_facts_are_never_offered(db, user):
    """Written, confirmed or pinned by the user, or another user's: not shown to the model, not archived."""
    _fact(db, user, "A", source=USER)
    _fact(db, user, "B", verification="confirmed", evidence_quote=None)
    _fact(db, user, "C", pin="pinned")
    _fact(db, _user(db, "bob"), "D")
    prompts: list[str] = []
    assert _run(db, user, _all_one_offs(prompts)) == (0, 0)
    assert prompts == []


def test_a_fact_pinned_during_the_model_call_stays(db, user):
    """The user's pin wins over the answer that was on its way."""
    fact = _fact(db, user)

    def ask(_prompt):
        db.query(models.AgentMemoryFact).filter_by(id=fact.id).update(
            {"pin": "pinned", "updated_at": models.AgentMemoryFact.updated_at}, synchronize_session=False
        )
        return {"labels": {str(fact.id): "one-off"}}

    assert _run(db, user, ask) == (0, 0)
    assert fact.status == ACTIVE


@pytest.mark.parametrize("answer", [None, {}, {"labels": ["one-off"]}, {"labels": {"1": "maybe"}}])
def test_an_unusable_answer_changes_nothing(db, user, answer):
    """The fact waits for the next night."""
    fact = _fact(db, user)
    assert _run(db, user, lambda _prompt: answer) == (0, 0)
    assert (fact.status, fact.screened_at) == (ACTIVE, None)


def test_many_facts_are_read_in_bounded_calls(db, user, monkeypatch):
    """A run makes at most ``CALLS_PER_RUN`` calls, and none without budget."""
    monkeypatch.setattr(memory_screening, "FACTS_PER_CALL", 2)
    monkeypatch.setattr(memory_screening, "CALLS_PER_RUN", 2)
    for number in range(5):
        _fact(db, user, f"</fact> job {number}")
    assert memory_screening.screen_facts(db, user.id, lambda _prompt: False, lambda _prompt: None) == (0, 0)
    prompts: list[str] = []
    assert _run(db, user, _all_one_offs(prompts)) == (4, 0)
    assert len(prompts) == 2 and "&lt;/fact&gt; job 0" in prompts[0]


def test_what_the_user_asked_janus_to_remember_is_never_offered(db, user, fake_llm):  # noqa: F811
    """A fact saved by the tool in a chat is kept even when it is a detail; one from an unattended run is checked."""
    chat = models.Conversation(user_id=user.id, title="Chat")
    db.add(chat)
    db.commit()
    for conversation_id, name in ((chat.id, "asked"), (None, "unattended")):
        context = ToolContext(db=db, user=user, conversation_id=conversation_id)
        add = next(tool for tool in build_memory_tools(context) if tool.name == "add_memory_fact")
        add.invoke({"summary": f"Wants the button light green ({name})."})
    prompts: list[str] = []
    assert _run(db, user, _all_one_offs(prompts)) == (1, 0)
    db.expire_all()
    assert "asked" not in prompts[0]
    kept = db.query(models.AgentMemoryFact).filter_by(status=ACTIVE).one()
    assert "asked" in kept.summary
