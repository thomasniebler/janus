"""The action inbox: one owner-scoped list of what waits for the user, and the low-risk actions on it.

The inbox aggregates existing sources (stored rows, and the approvals live chats wait for) and adds no
state of its own; each item stays owned by its model,
so acting in the dashboard and from a device cannot disagree. A device token may only take the actions
listed per item (``mark_read``, ``dismiss``); approvals stay in the web app (``risk = "needs_web"``
or simply not offered), because approving, for example, a trigger proposal writes the fingerprint that
lets an unattended run use its tools (JAN-235).

Titles and summaries are written from outside content (mail, calendar, models), so they are cut to a
short plain-text form (:func:`clean_text`) and documented as untrusted for every client.
"""

from __future__ import annotations

import unicodedata
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any

from janus import models
from janus.schemas.inbox import InboxItem
from janus.services import a2a_peer_questions as peer_questions
from janus.services import coach_questions, live_chats, vacation_service
from janus.services.base import BaseService
from janus.services.local_planner_service import LocalPlannerService

#: Items taken from each source, and the list's overall cap.
PER_SOURCE_LIMIT = 20
MAX_ITEMS = 50
TITLE_CHARS = 120
SUMMARY_CHARS = 300
#: How long a chat approval waits before the inbox lists it.
APPROVAL_DELAY = timedelta(seconds=20)


#: kind -> the actions a device token may take on it.
ACTIONS: dict[str, tuple[str, ...]] = {
    # Approving runs a tool with the arguments the card shows: web app only.
    "chat_approval": (),
    # Dismissing is Skip; the answer itself needs the page.
    "coach_question": ("dismiss",),
    "conversation": ("mark_read",),
    "planner_suggestion": ("dismiss",),
    "trigger_proposal": (),
    # Approving sends the owner's data to another instance: web app only.
    "peer_question": (),
    "vacation_proposal": ("dismiss",),
}


class InboxError(LookupError):
    """Raised for an unknown kind or action, or an item that is not the owner's."""


def clean_text(value: object, limit: int) -> str:
    """Collapse whitespace, drop control and format (zero-width, bidi) characters, and cut to ``limit`` characters.

    Unicode categories rather than a regex over escaped code-point ranges: such a character class crashes a
    Semgrep community rule's parser, which would fail the security scan.
    """
    text = "".join(" " if unicodedata.category(char) in ("Cc", "Cf") else char for char in str(value or ""))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _naive_utc(moment: datetime | None) -> datetime:
    if moment is None:
        return datetime.now(UTC).replace(tzinfo=None)
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def _item(kind: str, item_id: int, title: str, summary: str, created_at: datetime | None, open_url: str) -> InboxItem:
    actions = ACTIONS[kind]
    return InboxItem(
        kind=kind,  # type: ignore[arg-type]
        id=item_id,
        title=clean_text(title, TITLE_CHARS) or "(untitled)",
        summary=clean_text(summary, SUMMARY_CHARS),
        created_at=_naive_utc(created_at),
        risk="low" if actions else "needs_web",
        actions=list(actions),  # type: ignore[arg-type]
        open_url=open_url,
    )


class InboxService(BaseService):
    """Lists the owner's open items and runs the safe actions on them."""

    def list_items(self, user: models.User, *, for_device: bool = False) -> list[InboxItem]:
        """Return the owner's open items, newest first, capped at :data:`MAX_ITEMS`.

        Devices announce every item they have not seen, so a device (``for_device``) never gets the items that
        arrived during a vacation, not even afterwards: the digest covers them.
        """
        items = [
            *self._chat_approvals(user),
            *self._coach_questions(user),
            *self._conversations(user),
            *self._planner_suggestions(user),
            *self._trigger_proposals(user),
            *self._peer_questions(user),
            *self._vacation_proposals(user),
        ]
        if for_device:
            held = vacation_service.held_from_devices(self.db, user.id, [_naive_utc(i.created_at) for i in items])
            items = [item for item, is_held in zip(items, held, strict=True) if not is_held]
        items.sort(key=lambda entry: (entry.created_at, entry.id), reverse=True)
        return items[:MAX_ITEMS]

    def act(self, user: models.User, kind: str, item_id: int, action: str) -> None:
        """Run ``action`` on one of the owner's items; unknown or foreign items look the same."""
        if action not in ACTIONS.get(kind, ()):
            raise InboxError("unknown inbox item kind or action")
        if kind == "conversation":
            conversation = self._owned_unread_conversation(user, item_id)
            if conversation is None:
                raise InboxError("not found")
            conversation.unread = False
            self.db.commit()
        elif kind == "planner_suggestion":
            self._require_pending(models.PlannerSuggestion, item_id, user.id, models.PlannerSuggestionStatus.PENDING)
            if LocalPlannerService(self.db).dismiss_suggestion(user.id, item_id) is None:
                raise InboxError("not found")

        elif kind == "coach_question":
            if not coach_questions.dismiss(self.db, user.id, item_id):
                raise InboxError("not found")

        elif kind == "vacation_proposal":
            period = vacation_service.get_owned(self.db, user.id, item_id)
            if period is None or period.status != vacation_service.PROPOSED:
                raise InboxError("not found")
            vacation_service.dismiss(self.db, period)

    def _coach_questions(self, user: models.User) -> list[InboxItem]:
        return [
            _item("coach_question", row.id, title, coach.name, row.created_at, "/coaches")
            for coach, row, title in coach_questions.waiting(self.db, user.id)
        ]

    def _vacation_proposals(self, user: models.User) -> list[InboxItem]:
        return [
            _item(
                "vacation_proposal",
                period.id,
                f"Vacation mode from {period.start_date:%b %d} to {period.end_date:%b %d}?",
                f"Found in your calendar: {period.title or 'vacation'}",
                period.created_at,
                "/settings?tab=briefing",
            )
            for period in vacation_service.proposals(self.db, user.id)
        ]

    def _require_pending(self, model: Any, item_id: int, user_id: int, pending: Any) -> None:
        """Refuse an action on an item that is not the owner's or no longer open: the inbox lists only open items."""
        found = (
            self.db.query(model.id)
            .filter(model.id == item_id, model.user_id == user_id, model.status == pending)
            .first()
        )
        if found is None:
            raise InboxError("not found")

    def _owned_unread_conversation(self, user: models.User, conversation_id: int) -> models.Conversation | None:
        return (
            self.db.query(models.Conversation)
            .filter(
                models.Conversation.id == conversation_id,
                models.Conversation.user_id == user.id,
                models.Conversation.origin == models.ConversationOrigin.JANUS.value,
            )
            .first()
        )

    def _conversations(self, user: models.User) -> list[InboxItem]:
        rows = (
            self.db.query(models.Conversation)
            .filter(
                models.Conversation.user_id == user.id,
                models.Conversation.origin == models.ConversationOrigin.JANUS.value,
                models.Conversation.unread.is_(True),
            )
            .order_by(models.Conversation.created_at.desc())
            .limit(PER_SOURCE_LIMIT)
            .all()
        )
        items = []
        for conversation in rows:
            first = conversation.messages[0].content if conversation.messages else ""
            items.append(
                _item(
                    "conversation",
                    conversation.id,
                    conversation.title or "Janus started a conversation",
                    first,
                    conversation.created_at,
                    f"/chat?conversation={conversation.id}",
                )
            )
        return items

    def _chat_approvals(self, user: models.User) -> list[InboxItem]:
        """Tool calls that have waited for the owner in a chat for a while; they expire unanswered.

        The delay keeps a card the owner is looking at, and answers right away, out of the notifications.
        """
        overdue = datetime.now(UTC) - APPROVAL_DELAY
        waiting = [entry for entry in live_chats.waiting_approvals(user.id) if entry[1].since <= overdue]
        if not waiting:
            return []
        ids = {conversation_id for conversation_id, _approval in waiting}
        titles = {
            row.id: row.title
            for row in self.db.query(models.Conversation.id, models.Conversation.title).filter(
                models.Conversation.id.in_(ids), models.Conversation.user_id == user.id
            )
        }
        return [
            _item(
                "chat_approval",
                # Calls have string ids; devices only need one that stays the same while the call waits.
                zlib.crc32(approval.call_id.encode()),
                f"Allow {approval.tool}?",
                f"Waiting in the chat: {titles.get(conversation_id) or 'New chat'}",
                approval.since,
                f"/chat?conversation={conversation_id}",
            )
            for conversation_id, approval in waiting[:PER_SOURCE_LIMIT]
        ]

    def _planner_suggestions(self, user: models.User) -> list[InboxItem]:
        suggestions: list[dict[str, Any]] = LocalPlannerService(self.db).list_suggestions(user.id)[:PER_SOURCE_LIMIT]
        return [
            _item(
                "planner_suggestion",
                int(entry["id"]),
                entry.get("title") or str(entry.get("suggestion_type") or "Planner suggestion"),
                entry.get("reason") or entry.get("description") or "",
                entry.get("created_at"),
                "/planner",
            )
            for entry in suggestions
        ]

    def _peer_questions(self, user: models.User) -> list[InboxItem]:
        rows = peer_questions.awaiting_for_user(self.db, user.id, PER_SOURCE_LIMIT)
        self.db.commit()  # settling may have expired or finished questions
        names = {peer.id: peer.name for peer in self.db.query(models.A2APeer).filter(models.A2APeer.user_id == user.id)}
        return [
            _item(
                "peer_question",
                row.id,
                f"{names.get(row.peer_id, 'A peer')} asks",
                row.question,
                row.created_at,
                "/settings?tab=tools#peer-questions",
            )
            for row in rows
        ]

    def _trigger_proposals(self, user: models.User) -> list[InboxItem]:
        rows = (
            self.db.query(models.TriggerDefinition)
            .filter(
                models.TriggerDefinition.user_id == user.id,
                models.TriggerDefinition.proposal_status == models.TriggerProposalStatus.PROPOSED.value,
            )
            .order_by(models.TriggerDefinition.created_at.desc())
            .limit(PER_SOURCE_LIMIT)
            .all()
        )
        return [
            _item(
                "trigger_proposal",
                row.id,
                f"Automation proposed: {row.name}",
                row.objective,
                row.created_at,
                "/settings?tab=runtime",
            )
            for row in rows
        ]


__all__ = ["ACTIONS", "MAX_ITEMS", "InboxError", "InboxService", "clean_text"]
