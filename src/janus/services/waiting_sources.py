"""The sources of "what waits for the user" that Janus ships, registered in ``question_sources``.

None adds state: every item belongs to the feature that asks and is answered through that feature's own route.
Titles and details come from outside content (mail, calendar, models), so they are cut to a short plain-text form
(:func:`clean_text`) and documented as untrusted for every client.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Collection
from datetime import timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from janus import models
from janus.coaches import questions as coach_questions
from janus.schemas.topics import TopicRef
from janus.schemas.waiting import (
    ApprovalDetail,
    QuestionDetail,
    SuggestionDetail,
    ThreadRef,
    WaitingItem,
    WaitingKind,
)
from janus.services import a2a_peer_questions, chat_approvals, mail_cards, memory_aging, memory_proposals
from janus.services import vacation_service as vacations
from janus.services.chat_questions import REPLIES
from janus.services.local_planner_service import LocalPlannerService
from janus.services.question_sources import DeviceSide, Question, QuestionSource, register
from janus.time_utils import utcnow

#: Items taken from each source.
PER_SOURCE_LIMIT = 20
TITLE_CHARS = 120
SUMMARY_CHARS = 300
#: A thread's question the user left alone for this long is not listed any more; the thread keeps it.
QUESTION_WINDOW = timedelta(days=14)
#: How long a chat approval waits before a device hears of it: a card the owner is looking at, and answers right
#: away, stays out of the notifications.
APPROVAL_DELAY = timedelta(seconds=20)


def clean_text(value: object, limit: int) -> str:
    """Collapse whitespace, drop control and format (zero-width, bidi) characters, and cut to ``limit`` characters.

    Unicode categories rather than a regex over escaped code-point ranges: such a character class crashes a
    Semgrep community rule's parser, which would fail the security scan.
    """
    text = "".join(" " if unicodedata.category(char) in ("Cc", "Cf") else char for char in str(value or ""))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _item(kind: WaitingKind, item_id: int, title: object, detail: object, **rest: Any) -> WaitingItem:
    return WaitingItem(
        kind=kind,
        id=item_id,
        title=clean_text(title, TITLE_CHARS) or "(untitled)",
        detail=clean_text(detail, SUMMARY_CHARS),
        **rest,
    )


def _chat(conversation: models.Conversation) -> dict[str, object]:
    """Where an item was asked: the conversation, its topic, and the way there."""
    title = clean_text(conversation.title, TITLE_CHARS) or "New chat"
    return {
        "thread": ThreadRef(id=conversation.id, title=title, is_main=bool(conversation.is_main)),
        "topic": _topic(conversation.topic),
        "open_url": f"/chat?conversation={conversation.id}",
    }


def _topic(topic: models.TrackedTopic | None) -> TopicRef | None:
    return None if topic is None else TopicRef.model_validate(topic)


def _approvals(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    """Tool calls that wait for the owner in a chat; they stay until the owner answers."""
    rows = chat_approvals.waiting(db, user.id)
    chat = models.Conversation
    chats = {
        row.id: row
        for row in db.query(chat).filter(chat.user_id == user.id, chat.id.in_({row.conversation_id for row in rows}))
    }
    return [
        Question(
            _item(
                "approval",
                row.id,
                f"{row.display_name}?",
                row.reason,
                is_blocking=True,
                created_at=row.created_at,
                approval=ApprovalDetail(
                    call_id=row.call_id,
                    tool_id=row.tool_id,
                    tool_name=row.tool_name,
                    display_name=row.display_name,
                    risk_level=row.risk_level,
                    reason=row.reason,
                    args=chat_approvals.shown_args(row),
                ),
                **_chat(chats[row.conversation_id]),
            ),
            device_title=f"Allow {row.display_name}?",
            device_summary=f"Waiting in the chat: {chats[row.conversation_id].title or 'New chat'}",
        )
        for row in rows
        if row.conversation_id in chats
    ]


def open_questions(db: Session, user_id: int) -> list[WaitingItem]:
    """The open questions under the newest message of the user's open threads; news without answers to pick is none."""
    message, block, chat = models.ConversationMessage, models.ConversationUIBlock, models.Conversation
    newest = db.query(func.max(message.id)).group_by(message.conversation_id)
    rows = (
        db.query(block, message, chat)
        .join(message, message.id == block.message_id)
        .join(chat, chat.id == message.conversation_id)
        .filter(
            chat.user_id == user_id,
            chat.parent_id.is_not(None),
            chat.done_at.is_(None),
            message.id.in_(newest.filter(message.created_at >= utcnow() - QUESTION_WINDOW)),
            block.block_type == REPLIES,
            block.answered_at.is_(None),
        )
        .order_by(block.id.desc())
    )
    asking = [(row, asked, conversation) for row, asked, conversation in rows if row.payload.get("options")]
    return [
        _item(
            "question",
            row.id,
            row.payload.get("title") or conversation.title,
            "",
            is_blocking=True,
            created_at=asked.created_at,
            question=QuestionDetail(block_id=row.block_id, options=row.payload["options"]),
            **_chat(conversation),
        )
        for row, asked, conversation in asking[:PER_SOURCE_LIMIT]
    ]


def _thread_questions(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [Question(item) for item in open_questions(db, user.id)]


def _mail(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [
        Question(
            _item(
                "mail",
                mail["id"],
                mail["subject"] or "(no subject)",
                mail["sender"],
                created_at=mail["received_at"],
                open_url=f"/emails?email={mail['id']}",
            )
        )
        for mail in mail_cards.relevant(db, user.id)["needs_answer"]
    ]


def _suggestions(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [
        Question(
            _item(
                "planner_suggestion",
                row["id"],
                row["title"],
                row["reason"],
                created_at=row["created_at"],
                open_url="/day",
                suggestion=SuggestionDetail(
                    suggestion_type=row["suggestion_type"],
                    when=row["start_time"] or row["due_at"],
                    all_day=bool(row["all_day"]),
                    sender=row["source_email_sender"],
                ),
            ),
            device_title=row.get("title") or str(row.get("suggestion_type") or "Planner suggestion"),
            device_summary=row.get("reason") or row.get("description") or "",
        )
        for row in LocalPlannerService(db).list_suggestions(user.id)[:PER_SOURCE_LIMIT]
    ]


def _dismiss_suggestion(db: Session, user: models.User, item_id: int) -> bool:
    suggestion = models.PlannerSuggestion
    pending = (
        db.query(suggestion.id)
        .filter(
            suggestion.id == item_id,
            suggestion.user_id == user.id,
            suggestion.status == models.PlannerSuggestionStatus.PENDING,
        )
        .first()
    )
    return pending is not None and LocalPlannerService(db).dismiss_suggestion(user.id, item_id) is not None


def _coaches(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [
        Question(_item("coach_question", row.id, title, coach.name, created_at=row.created_at, open_url="/coaches"))
        for coach, row, title in coach_questions.waiting(db, user.id)
    ]


def _peers(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    rows = a2a_peer_questions.awaiting_for_user(db, user.id, PER_SOURCE_LIMIT)
    db.commit()  # settling may have expired or finished questions
    names = {peer.id: peer.name for peer in db.query(models.A2APeer).filter(models.A2APeer.user_id == user.id)}
    return [
        Question(
            _item(
                "peer_question",
                row.id,
                f"May I answer a question from {names.get(row.peer_id, 'another agent')}?",
                row.question,
                created_at=row.created_at,
                open_url="/settings?tab=tools#peer-questions",
            ),
            device_title=f"{names.get(row.peer_id, 'A peer')} asks",
        )
        for row in rows
    ]


def _news(db: Session, user: models.User, asked_in: Collection[int]) -> list[Question]:
    """Chats Janus started that the user has not opened, unless their question is listed itself."""
    chat = models.Conversation
    rows = (
        db.query(chat)
        .filter(
            chat.user_id == user.id,
            chat.origin == models.ConversationOrigin.JANUS.value,
            chat.unread.is_(True),
            chat.id.not_in(asked_in),
        )
        .order_by(chat.created_at.desc())
        .limit(PER_SOURCE_LIMIT)
    )
    return [
        Question(
            _item("conversation", row.id, row.title, "", created_at=row.created_at, **_chat(row)),
            device_title=row.title or "Janus started a conversation",
            device_summary=row.messages[0].content if row.messages else "",
        )
        for row in rows
    ]


def _mark_read(db: Session, user: models.User, item_id: int) -> bool:
    chat = models.Conversation
    conversation = (
        db.query(chat)
        .filter(chat.id == item_id, chat.user_id == user.id, chat.origin == models.ConversationOrigin.JANUS.value)
        .first()
    )
    if conversation is None:
        return False
    conversation.unread = False
    db.commit()
    return True


def _automations(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    definition = models.TriggerDefinition
    rows = (
        db.query(definition)
        .filter(
            definition.user_id == user.id,
            definition.proposal_status == models.TriggerProposalStatus.PROPOSED.value,
        )
        .order_by(definition.created_at.desc())
        .limit(PER_SOURCE_LIMIT)
    )
    return [
        Question(
            _item(
                "trigger_proposal",
                row.id,
                row.name,
                row.objective,
                created_at=row.created_at,
                open_url="/automations",
                topic=_topic(row.topic),
            ),
            device_title=f"Automation proposed: {row.name}",
        )
        for row in rows
    ]


def _vacations(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [
        Question(
            _item(
                "vacation_proposal",
                period.id,
                f"Vacation mode from {period.start_date:%b %d} to {period.end_date:%b %d}?",
                f"Found in your calendar: {period.title or 'vacation'}",
                created_at=period.created_at,
                open_url="/automations?tab=briefing",
            )
        )
        for period in vacations.proposals(db, user.id)
    ]


def _memory_checks(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [
        Question(
            _item(
                "memory_check",
                fact.id,
                f"Is this still true? {fact.summary}",
                (
                    f"You confirmed it on {fact.user_confirmed_at:%b %d, %Y}."
                    if fact.user_confirmed_at
                    else f"I learned it on {fact.created_at:%b %d, %Y}."
                )
                + f" I have used it {fact.access_count} times.",
                created_at=fact.confirm_asked_at,
                open_url="/memory",
            )
        )
        for fact in memory_aging.asked(db, user.id)
    ]


def _memory_questions(db: Session, user: models.User, _asked_in: Collection[int]) -> list[Question]:
    return [
        Question(
            _item(
                "memory_question",
                fact.id,
                f"Should I remember this? {fact.summary}",
                f'You said: "{fact.evidence_quote}"' if fact.evidence_quote else None,
                created_at=fact.created_at,
                open_url="/memory",
            )
        )
        for fact in memory_proposals.open_questions(db, user.id)
    ]


def _dismiss_vacation(db: Session, user: models.User, item_id: int) -> bool:
    period = vacations.get_owned(db, user.id, item_id)
    if period is None or period.status != vacations.PROPOSED:
        return False
    vacations.dismiss(db, period)
    return True


# What blocks work first; a device may approve nothing (approving runs a tool, lets an automation use its tools, or
# sends the owner's data to another instance), so those sources have no actions.
register(
    QuestionSource("approval", _approvals, blocking=True, device=DeviceSide("chat_approval", hold_back=APPROVAL_DELAY))
)
register(QuestionSource("question", _thread_questions, blocking=True))
register(QuestionSource("mail", _mail))
register(
    QuestionSource(
        "planner_suggestion", _suggestions, device=DeviceSide("planner_suggestion", ("dismiss",), _dismiss_suggestion)
    )
)
register(
    QuestionSource(
        "coach_question",
        _coaches,
        # Dismissing is Skip; the answer itself needs the page.
        device=DeviceSide(
            "coach_question", ("dismiss",), lambda db, user, item_id: coach_questions.dismiss(db, user.id, item_id)
        ),
    )
)
register(QuestionSource("peer_question", _peers, device=DeviceSide("peer_question")))
register(QuestionSource("conversation", _news, device=DeviceSide("conversation", ("mark_read",), _mark_read)))
register(QuestionSource("trigger_proposal", _automations, device=DeviceSide("trigger_proposal")))
register(
    QuestionSource(
        "vacation_proposal", _vacations, device=DeviceSide("vacation_proposal", ("dismiss",), _dismiss_vacation)
    )
)
# Last: nothing stands still for it.
register(QuestionSource("memory_check", _memory_checks))
register(QuestionSource("memory_question", _memory_questions))

__all__ = ["PER_SOURCE_LIMIT", "QUESTION_WINDOW", "SUMMARY_CHARS", "TITLE_CHARS", "clean_text", "open_questions"]
