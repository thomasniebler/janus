"""The "Waiting for you" list: what is in it, in which part, and for whom."""

from datetime import timedelta

import pytest
from thread_fixtures import main_chat
from thread_fixtures import user as user

from janus import models
from janus.services import chat_questions, waiting_list
from janus.time_utils import utcnow


def _asking_thread(
    db, user, main: int, title: str, *, days: int = 0, options=("The first", "The second"), **more
) -> models.Conversation:
    """A thread whose newest message asks something."""
    thread = models.Conversation(user_id=user.id, parent_id=main, title=title, **more)
    asked = models.ConversationMessage(
        role=models.MessageRole.ASSISTANT, content="Here they are.", created_at=utcnow() - timedelta(days=days)
    )
    chat_questions.add_question(asked, "Which quote?", options)
    thread.messages.append(asked)
    db.add(thread)
    db.commit()
    return thread


def _items(client) -> list[dict]:
    return client.get("/api/waiting").json()["items"]


def test_a_threads_question_is_listed_until_it_is_answered(client, db, user):
    """With its thread, topic and answers; Skip takes it off."""
    topic = models.TrackedTopic(user_id=user.id, slug="kitchen", title="Kitchen", origin="manual")
    db.add(topic)
    db.commit()
    thread = _asking_thread(db, user, main_chat(client), "Compare quotes", topic_id=topic.id)
    (item,) = _items(client)
    assert (item["kind"], item["is_blocking"], item["title"]) == ("question", True, "Which quote?")
    assert (item["thread"]["title"], item["topic"]["title"]) == ("Compare quotes", "Kitchen")
    assert item["question"]["options"] == ["The first", "The second"]
    url = f"/api/conversations/{thread.id}/ui-blocks/{item['question']['block_id']}/answer"
    assert client.post(url, json={"option": None}).status_code == 200
    assert _items(client) == []


@pytest.mark.parametrize("case", ["old", "done", "went on", "main chat", "foreign"])
def test_what_nobody_waits_for_is_not_listed(client, db, user, case):
    """Questions of long ago, of finished threads, that the talk went past, of the main chat, or of someone else."""
    main = main_chat(client)
    if case == "main chat":
        thread = _asking_thread(db, user, main, "x")
        thread.parent_id = None
    elif case == "foreign":
        other = models.User(username="other", hashed_password="x")
        db.add(other)
        db.commit()
        _asking_thread(db, other, main, "x")
    else:
        thread = _asking_thread(db, user, main, "x", days=15 if case == "old" else 0)
        if case == "done":
            thread.done_at = utcnow()
        if case == "went on":
            thread.messages.append(models.ConversationMessage(role=models.MessageRole.USER, content="Neither"))
    db.commit()
    assert _items(client) == []


def test_a_chat_janus_opened_is_listed_once(client, db, user):
    """As its question when it offers answers, else as news, which blocks nothing."""
    main = main_chat(client)
    more = {"origin": models.ConversationOrigin.JANUS.value, "unread": True}
    _asking_thread(db, user, main, "Asks", **more)
    _asking_thread(db, user, main, "Tells", options=(), **more)
    assert [(item["kind"], item["thread"]["title"], item["is_blocking"]) for item in _items(client)] == [
        ("question", "Asks", True),
        ("conversation", "Tells", False),
    ]


def test_everything_else_comes_after_what_blocks_work(client, db, user):
    """Each kind says what it is; housekeeping is counted apart."""
    account = models.EmailAccount(user_id=user.id, name="Mine", email="me@example.org")
    db.add(account)
    db.flush()
    db.add_all(
        [
            models.EmailRecord(
                account_id=account.id,
                message_id="m1",
                sender="Anna <anna@example.org>",
                subject="Saturday?",
                received_at=utcnow(),
                needs_reply=True,
            ),
            models.PlannerSuggestion(
                user_id=user.id,
                suggestion_type=models.PlannerSuggestionType.EVENT,
                status=models.PlannerSuggestionStatus.PENDING,
                title="Parents' evening",
                start_time=utcnow(),
            ),
            models.TriggerDefinition(
                user_id=user.id,
                name="Check quotes",
                objective="Look every Monday",
                proposal_status=models.TriggerProposalStatus.PROPOSED.value,
                enabled=False,
            ),
            models.VacationPeriod(
                user_id=user.id,
                status="proposed",
                start_date=utcnow().date() + timedelta(days=5),
                end_date=utcnow().date() + timedelta(days=9),
                starts_at=utcnow() + timedelta(days=5),
                ends_at=utcnow() + timedelta(days=9),
                title="Sea",
                source="calendar",
            ),
            models.CharacterStateProposal(user_id=user.id, status="proposed", changes={}, rationale="x"),
        ]
    )
    _asking_thread(db, user, main_chat(client), "Asks")
    listed = waiting_list.of(db, user)
    kinds = [item.kind for item in listed.items]
    assert kinds[0] == "question"
    assert set(kinds[1:]) == {"mail", "planner_suggestion", "trigger_proposal", "vacation_proposal"}
    assert not any(item.is_blocking for item in listed.items[1:])
    suggestion = next(item.suggestion for item in listed.items if item.suggestion)
    assert suggestion.suggestion_type == "event" and suggestion.when is not None
    assert [(entry.kind, entry.count) for entry in listed.tidying] == [("character", 1)]


def test_the_list_needs_a_session(client):
    """Nobody else reads it."""
    assert client.get("/api/waiting").status_code == 401
