"""Everything that waits for the user, in one list: the "Waiting for you" page and the number the owl shows.

Like the action inbox (``services/inbox_service.py``, for devices) it adds no state: every item belongs to the
feature that asks, and is answered through that feature's own route. What blocks work comes first: approvals, and the
questions of threads that go on only with an answer.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Literal, get_args

from sqlalchemy import func
from sqlalchemy.orm import Session

from janus import models
from janus.schemas.topics import TopicRef
from janus.schemas.waiting import (
    ApprovalDetail,
    QuestionDetail,
    SuggestionDetail,
    ThreadRef,
    TidyingCount,
    WaitingItem,
    WaitingKind,
    WaitingList,
)
from janus.services import a2a_peer_questions, chat_approvals, coach_questions, mail_cards, suggestion_counts
from janus.services import vacation_service as vacations
from janus.services.chat_questions import REPLIES
from janus.services.inbox_service import PER_SOURCE_LIMIT, SUMMARY_CHARS, TITLE_CHARS, clean_text
from janus.services.local_planner_service import LocalPlannerService
from janus.time_utils import utcnow

#: A thread's question the user left alone for this long is not listed any more; the thread keeps it.
QUESTION_WINDOW = timedelta(days=14)
_TIDYING: tuple[Literal["knowledge", "wiki", "skills", "character"], ...] = get_args(
    TidyingCount.model_fields["kind"].annotation
)


def _item(kind: WaitingKind, item_id: int, title: object, detail: object, **rest) -> WaitingItem:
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


def _approvals(db: Session, user_id: int) -> list[WaitingItem]:
    rows = chat_approvals.waiting(db, user_id)
    chat = models.Conversation
    chats = {
        row.id: row
        for row in db.query(chat).filter(chat.user_id == user_id, chat.id.in_({row.conversation_id for row in rows}))
    }
    return [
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


def _mail(db: Session, user_id: int) -> list[WaitingItem]:
    return [
        _item(
            "mail",
            mail["id"],
            mail["subject"] or "(no subject)",
            mail["sender"],
            created_at=mail["received_at"],
            open_url=f"/emails?email={mail['id']}",
        )
        for mail in mail_cards.relevant(db, user_id)["needs_answer"]
    ]


def _suggestions(db: Session, user_id: int) -> list[WaitingItem]:
    return [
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
        )
        for row in LocalPlannerService(db).list_suggestions(user_id)[:PER_SOURCE_LIMIT]
    ]


def _coaches(db: Session, user_id: int) -> list[WaitingItem]:
    return [
        _item("coach_question", row.id, title, coach.name, created_at=row.created_at, open_url="/coaches")
        for coach, row, title in coach_questions.waiting(db, user_id)
    ]


def _peers(db: Session, user_id: int) -> list[WaitingItem]:
    rows = a2a_peer_questions.awaiting_for_user(db, user_id, PER_SOURCE_LIMIT)
    db.commit()  # settling may have expired or finished questions
    names = {peer.id: peer.name for peer in db.query(models.A2APeer).filter(models.A2APeer.user_id == user_id)}
    return [
        _item(
            "peer_question",
            row.id,
            f"May I answer a question from {names.get(row.peer_id, 'another agent')}?",
            row.question,
            created_at=row.created_at,
            open_url="/settings?tab=tools#peer-questions",
        )
        for row in rows
    ]


def _news(db: Session, user_id: int, already_listed: set[int]) -> list[WaitingItem]:
    """Chats Janus started that the user has not opened, unless their question is listed itself."""
    chat = models.Conversation
    rows = (
        db.query(chat)
        .filter(
            chat.user_id == user_id,
            chat.origin == models.ConversationOrigin.JANUS.value,
            chat.unread.is_(True),
            chat.id.not_in(already_listed),
        )
        .order_by(chat.created_at.desc())
        .limit(PER_SOURCE_LIMIT)
    )
    return [_item("conversation", row.id, row.title, "", created_at=row.created_at, **_chat(row)) for row in rows]


def _automations(db: Session, user_id: int) -> list[WaitingItem]:
    definition = models.TriggerDefinition
    rows = (
        db.query(definition)
        .filter(
            definition.user_id == user_id,
            definition.proposal_status == models.TriggerProposalStatus.PROPOSED.value,
        )
        .order_by(definition.created_at.desc())
        .limit(PER_SOURCE_LIMIT)
    )
    return [
        _item(
            "trigger_proposal",
            row.id,
            row.name,
            row.objective,
            created_at=row.created_at,
            open_url="/automations",
            topic=_topic(row.topic),
        )
        for row in rows
    ]


def _vacations(db: Session, user_id: int) -> list[WaitingItem]:
    return [
        _item(
            "vacation_proposal",
            period.id,
            f"Vacation mode from {period.start_date:%b %d} to {period.end_date:%b %d}?",
            f"Found in your calendar: {period.title or 'vacation'}",
            created_at=period.created_at,
            open_url="/automations?tab=briefing",
        )
        for period in vacations.proposals(db, user_id)
    ]


def of(db: Session, user: models.User) -> WaitingList:
    """The user's list."""
    blocking = [*_approvals(db, user.id), *open_questions(db, user.id)]
    asked_in = {item.thread.id for item in blocking if item.thread is not None}
    calm = [
        *_mail(db, user.id),
        *_suggestions(db, user.id),
        *_coaches(db, user.id),
        *_peers(db, user.id),
        *_news(db, user.id, asked_in),
        *_automations(db, user.id),
        *_vacations(db, user.id),
    ]
    for part in (blocking, calm):
        part.sort(key=lambda item: item.created_at, reverse=True)
    counts = suggestion_counts.counts(db, user)
    return WaitingList(
        items=[*blocking, *calm],
        tidying=[TidyingCount(kind=kind, count=counts[kind]) for kind in _TIDYING if counts[kind]],
    )


__all__ = ["QUESTION_WINDOW", "of", "open_questions"]
