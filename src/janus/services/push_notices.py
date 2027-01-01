"""What a user's devices are told about: the action inbox, replies, open questions, due tasks and important mail.

Like the inbox it adds no state. A :class:`Notice` is listed for as long as its occasion lasts; what each device
has been told, and when it is reminded, belongs to ``push_subscription_service.py``. Titles and bodies are
untrusted plain text.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from janus import models
from janus.services import mail_alert_filters, task_backends, waiting_list
from janus.services.inbox_service import TITLE_CHARS, InboxService, clean_text

INBOX_TITLES: dict[str, str] = {
    "chat_approval": "Janus needs your approval",
    "coach_question": "Your coach",
    "conversation": "Janus wrote to you",
    "planner_suggestion": "Planner suggestion",
    "trigger_proposal": "Automation proposal",
    "peer_question": "Question from a peer",
    "vacation_proposal": "Turn on vacation mode?",
}
#: Inbox items somebody waits for; the others are announced once.
_INBOX_REMINDERS = frozenset({"chat_approval", "coach_question", "peer_question"})
#: A question the user saw in the open chat is announced only when they leave it alone for this long.
QUESTION_DELAY = timedelta(minutes=10)
#: Replies, mail and due tasks older than this are no news any more (the server was off, a mailbox was imported).
NEWS_WINDOW = timedelta(days=1)
#: How long a due task stays listed, so that its reminders can go out.
TASK_WINDOW = timedelta(days=7)


@dataclass(frozen=True)
class Notice:
    """One thing a device may be told about."""

    key: str
    occasion: str
    title: str
    body: str
    url: str
    created_at: datetime
    #: Whether a device is reminded of it while it stays open.
    is_reminded: bool = False
    #: ``True``: not to be announced now (too early, too old, or another notice covers it).
    is_held: bool = False


def _inbox(db: Session, user: models.User, answered: set[int], covered: set[str], now: datetime) -> list[Notice]:
    return [
        Notice(
            key=f"{item.kind}:{item.id}",
            occasion="inbox",
            title=INBOX_TITLES.get(item.kind, "Janus"),
            body=item.title,
            url=item.open_url,
            created_at=item.created_at,
            is_reminded=item.kind in _INBOX_REMINDERS,
            # Old ones show up here when what covered them is over; they are no news.
            is_held=item.kind == "conversation"
            and (item.open_url in covered or item.created_at.replace(tzinfo=None) < now - NEWS_WINDOW),
        )
        for item in InboxService(db).list_items(user)
        if not (item.kind == "conversation" and item.id in answered)
    ]


def _questions(db: Session, user_id: int, now: datetime) -> list[Notice]:
    items = waiting_list.open_questions(db, user_id)
    chat = models.Conversation
    unread = {row.id for row in db.query(chat.id).filter(chat.user_id == user_id, chat.unread.is_(True))}
    return [
        Notice(
            key=f"question:{item.id}",
            occasion="questions",
            title="Janus has a question",
            body=item.title,
            url=item.open_url,
            created_at=item.created_at,
            is_reminded=True,
            is_held=item.thread.id not in unread and item.created_at.replace(tzinfo=None) > now - QUESTION_DELAY,
        )
        for item in items
        if item.thread is not None
    ]


def _replies(db: Session, user_id: int, now: datetime) -> list[tuple[int, Notice]]:
    """The newest message of every unread chat the user takes part in, with the chat's id."""
    chat, message = models.Conversation, models.ConversationMessage
    newest = (
        db.query(
            message.conversation_id,
            func.max(message.id).label("id"),
            # A chat Janus started and the user never answered is an inbox item.
            func.sum(case((message.role == models.MessageRole.USER, 1), else_=0)).label("from_user"),
        )
        .join(chat, chat.id == message.conversation_id)
        # A thread that Janus closed is unread until its result is seen; closing it oneself clears the mark.
        .filter(chat.user_id == user_id, chat.unread.is_(True))
        .group_by(message.conversation_id)
        .subquery()
    )
    rows = (
        db.query(chat, message.id, message.role, message.created_at)
        .join(newest, newest.c.conversation_id == chat.id)
        .join(message, message.id == newest.c.id)
        .filter(newest.c.from_user > 0)
    )
    return [
        (
            conversation.id,
            Notice(
                key=f"reply:{conversation.id}:{message_id}",
                occasion="replies",
                # A failed turn leaves the chat unread with the user's own message as the last one.
                title="Janus could not answer" if role == models.MessageRole.USER else "Janus answered",
                body="Main chat" if conversation.is_main else clean_text(conversation.title, TITLE_CHARS) or "New chat",
                url=f"/chat?conversation={conversation.id}",
                created_at=created_at,
                is_held=created_at < now - NEWS_WINDOW,
            ),
        )
        for conversation, message_id, role, created_at in rows
    ]


def _tasks(db: Session, user_id: int, now: datetime) -> list[Notice]:
    """Open tasks whose time has come; a task with a date only is due from the start of that day."""
    task = models.PlannerTask
    rows = task_backends.visible_tasks(db, user_id).filter(
        task.status != models.TaskStatus.DONE, task.due_at <= now, task.due_at >= now - TASK_WINDOW
    )
    return [
        Notice(
            # A task that gets a new date is announced again.
            key=f"task:{row.id}:{row.due_at:%Y%m%d%H%M}",
            occasion="tasks",
            title="Task due",
            body=clean_text(row.title, TITLE_CHARS) or "(untitled)",
            url="/day",
            created_at=row.due_at,
            is_reminded=True,
            is_held=row.due_at < now - NEWS_WINDOW,
        )
        for row in rows
    ]


def _mail(db: Session, user_id: int, now: datetime) -> list[Notice]:
    mail, account = models.EmailRecord, models.EmailAccount
    preference = (
        db.query(models.NotificationPreference).filter(models.NotificationPreference.user_id == user_id).first()
    )
    rows = (
        db.query(mail)
        .join(account, account.id == mail.account_id)
        .filter(
            account.user_id == user_id,
            mail.priority == models.Priority.IMPORTANT,
            mail.is_read.is_not(True),
            mail.received_at >= now - NEWS_WINDOW,
        )
    )
    return [
        Notice(
            key=f"mail:{row.id}",
            occasion="mail",
            title=clean_text(f"Mail from {row.sender}", TITLE_CHARS),
            body=clean_text(row.subject, TITLE_CHARS) or "(no subject)",
            url=f"/emails?email={row.id}",
            created_at=row.received_at,
        )
        for row in rows
        if mail_alert_filters.email_matches(row, preference)
    ]


def collect(db: Session, user: models.User, occasions: set[str], now: datetime) -> list[Notice]:
    """The notices of ``occasions``, newest first; ``now`` is naive UTC."""
    questions = _questions(db, user.id, now) if "questions" in occasions else []
    replies = _replies(db, user.id, now) if "replies" in occasions else []
    covered = {notice.url for notice in questions}
    notices = [
        *_inbox(db, user, {chat_id for chat_id, _notice in replies}, covered, now),
        *questions,
        *(notice for _chat_id, notice in replies if notice.url not in covered),
        *(_tasks(db, user.id, now) if "tasks" in occasions else []),
        *(_mail(db, user.id, now) if "mail" in occasions else []),
    ]
    return sorted(notices, key=lambda notice: notice.created_at.replace(tzinfo=None), reverse=True)


__all__ = ["INBOX_TITLES", "NEWS_WINDOW", "QUESTION_DELAY", "TASK_WINDOW", "Notice", "collect"]
