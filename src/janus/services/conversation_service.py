"""Owner-scoped persistence for Janus chat conversations (JAN-137, JAN-319)."""

import html
import re
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from markdown_it import MarkdownIt
from markdown_it.token import Token
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from janus import delegation_service, models
from janus.services import (
    artifacts,
    chat_approvals,
    chat_attachments,
    chat_questions,
    image_store,
    tool_undo,
    toolset_store,
)
from janus.services.base import BaseService
from janus.services.chat_threads import ChatThreadService
from janus.services.ui_blocks import UIBlockError
from janus.time_utils import utcnow

#: Conversations unattended runs may start for one owner per rolling day (JAN-319).
MAX_JANUS_CONVERSATIONS_PER_DAY = 5
JANUS_CONVERSATION_WINDOW = timedelta(days=1)
#: Conversations one unattended run may start (JAN-319).
MAX_JANUS_CONVERSATIONS_PER_RUN = 1
#: Longest title and opening message of a conversation Janus starts.
MAX_JANUS_CONVERSATION_TITLE_CHARS = 120
MAX_JANUS_CONVERSATION_MESSAGE_CHARS = 4000

#: What a Janus-started conversation must not contain (JAN-319): a URL with a
#: scheme, a protocol-relative or ``www.`` link, or a Markdown image. The chat
#: renders the opening message as Markdown, so an image would be fetched the
#: moment the user opens it, and a link could carry data a run read out of
#: Janus. App paths such as ``/automations?tab=runs`` stay allowed.
#:
#: This pattern runs on the *canonical* text (:func:`_canonical_text`), so a
#: backslash escape (``https\://``) or an entity (``https&#58;//``) cannot
#: hide a scheme from it; :func:`_link_destinations` additionally checks every
#: destination a CommonMark parser resolves.
_EXTERNAL_REFERENCE = re.compile(
    r"[a-z][a-z0-9+.-]*://|\b(?:https?|data|javascript|mailto|ftp|file):|(?<![\w/])//[^\s/]|\bwww\.|!\[",
    re.IGNORECASE,
)
#: CommonMark backslash escapes: a backslash before any ASCII punctuation character.
_BACKSLASH_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
#: Characters the URL parser drops or trims before reading a scheme (ASCII tab and
#: newlines anywhere, C0 controls and spaces at the ends).
_URL_IGNORED = re.compile(r"[\x00-\x20\x7f]")
#: The only link destinations a Janus-started conversation may use: an app path
#: (``/settings``, never ``//host`` or ``/\\host``), or an in-page anchor.
_APP_DESTINATION = re.compile(r"^(?:/(?![/\\])|#)")
_MAX_DECODE_ROUNDS = 5
_MARKDOWN = MarkdownIt("commonmark").enable(["table", "strikethrough"])


def _canonical_text(text: str) -> str:
    """Resolves entities and backslash escapes the way a Markdown renderer would, repeatedly.

    Decoding until nothing changes (bounded) is stricter than a renderer, which
    decodes once, so a doubly encoded scheme is refused too.
    """
    for _ in range(_MAX_DECODE_ROUNDS):
        decoded = _BACKSLASH_ESCAPE.sub(r"\1", html.unescape(text))
        if decoded == text:
            break
        text = decoded
    return text


def _iter_tokens(tokens: list[Token]) -> Iterator[Token]:
    for token in tokens:
        yield token
        if token.children:
            yield from _iter_tokens(token.children)


def _link_destinations(text: str) -> Iterator[str]:
    """Yields every link destination and image source CommonMark resolves (inline, reference, autolink).

    Images yield ``"!"``, which never passes :data:`_APP_DESTINATION`.
    """
    for token in _iter_tokens(_MARKDOWN.parse(text)):
        if token.type == "image":
            yield "!"
        elif token.type == "link_open":
            yield str(token.attrGet("href") or "")


def _is_app_destination(destination: str) -> bool:
    canonical = _URL_IGNORED.sub("", _canonical_text(unquote(destination)))
    return bool(_APP_DESTINATION.match(canonical))


class JanusConversationError(ValueError):
    """Raised when Janus may not start a conversation (content, run identity, or a limit)."""


class MainChatError(ValueError):
    """Raised when the main chat would be deleted: its threads belong to it."""


def _naive_utc(moment: datetime) -> datetime:
    """Stored timestamps are naive UTC; compare against the same."""
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def _clean_title(title: str) -> str:
    cleaned = " ".join((title or "").split())
    if not cleaned:
        raise JanusConversationError("title must not be empty")
    if len(cleaned) > MAX_JANUS_CONVERSATION_TITLE_CHARS:
        raise JanusConversationError(f"title must be at most {MAX_JANUS_CONVERSATION_TITLE_CHARS} characters")
    return cleaned


def _clean_message(message: str) -> str:
    cleaned = (message or "").strip()
    if not cleaned:
        raise JanusConversationError("message must not be empty")
    if len(cleaned) > MAX_JANUS_CONVERSATION_MESSAGE_CHARS:
        raise JanusConversationError(
            f"message must be at most {MAX_JANUS_CONVERSATION_MESSAGE_CHARS} characters; summarize it"
        )
    return cleaned


def _refuse_external_references(*texts: str) -> None:
    for text in texts:
        if (
            _EXTERNAL_REFERENCE.search(text)
            or _EXTERNAL_REFERENCE.search(_canonical_text(text))
            or not all(_is_app_destination(destination) for destination in _link_destinations(text))
        ):
            raise JanusConversationError(
                "a conversation Janus starts may not contain links to other sites, URLs, or images; "
                "describe the item in words (links inside Janus such as /settings are fine)"
            )


def refuse_external_references(*texts: str) -> None:
    """Raise :class:`JanusConversationError` when any text holds a URL, an off-site link, or an image (JAN-319).

    The same check guards every text Janus pushes to the owner unprompted (the secretary's WhatsApp alert).
    """
    _refuse_external_references(*texts)


def owner_lock_statement(user_id: int):
    """The ``SELECT ... FOR UPDATE`` on the owner's ``users`` row that serializes Janus conversation starts."""
    return select(models.User.id).where(models.User.id == user_id).with_for_update()


class ConversationService(BaseService):
    """Reads and mutates chat conversations, always scoped to one owner.

    Every lookup filters on ``user_id``; a conversation that does not exist and
    one owned by another user are indistinguishable to callers (``None`` /
    ``False``), so routers answer both with the same non-disclosing 404.
    """

    def list_conversations_for_user(self, user_id: int) -> list[models.Conversation]:
        """Returns ``user_id``'s conversations, most recently updated first."""
        return (
            self.db.query(models.Conversation)
            .filter(models.Conversation.user_id == user_id)
            .order_by(models.Conversation.updated_at.desc())
            .all()
        )

    def create_conversation_for_user(self, user_id: int, title: str | None = None) -> models.Conversation:
        """Creates an empty conversation owned by ``user_id``."""
        conversation = models.Conversation(user_id=user_id, title=title)
        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)
        return conversation

    def get_conversation_for_user(self, conversation_id: int, user_id: int) -> models.Conversation | None:
        """Returns a conversation only if it belongs to ``user_id``."""
        return (
            self.db.query(models.Conversation)
            .filter(
                models.Conversation.id == conversation_id,
                models.Conversation.user_id == user_id,
            )
            .first()
        )

    def messages_page(
        self, conversation: models.Conversation, *, limit: int, before: int | None = None
    ) -> tuple[list[models.ConversationMessage], bool]:
        """The newest ``limit`` messages (older than the message ``before``), oldest first; whether older ones exist."""
        message = models.ConversationMessage
        query = self.db.query(message).filter(message.conversation_id == conversation.id)
        if before is not None:
            query = query.filter(message.id < before)
        rows = query.order_by(message.id.desc()).limit(limit + 1).all()
        return rows[:limit][::-1], len(rows) > limit

    def mark_read_for_user(self, conversation: models.Conversation) -> None:
        """Clears the *new* marker once the owner opens the conversation (JAN-319)."""
        if conversation.unread:
            conversation.unread = False
            flag_modified(conversation, "updated_at")  # reading is no activity: keep the date
            self.db.commit()
            self.db.refresh(conversation)

    def mark_seen_for_user(self, conversation: models.Conversation) -> None:
        """The owner looks at the conversation now: nothing in it is new any more."""
        conversation.unread = False
        conversation.seen_at = utcnow()
        flag_modified(conversation, "updated_at")  # looking is no activity: keep the date
        self.db.commit()
        self.db.refresh(conversation)

    def count_janus_conversations_since(self, user_id: int, since: datetime) -> int:
        """Counts the conversations unattended runs started for ``user_id`` since ``since``; digests are not theirs."""
        return (
            self.db.query(models.Conversation)
            .filter(
                models.Conversation.user_id == user_id,
                models.Conversation.origin == models.ConversationOrigin.JANUS.value,
                models.Conversation.origin_trigger_id.is_not(None),
                models.Conversation.created_at >= _naive_utc(since),
            )
            .count()
        )

    def count_janus_conversations_of_run(self, user_id: int, trigger_id: str) -> int:
        """Counts the conversations one unattended run started for ``user_id``."""
        return (
            self.db.query(models.Conversation)
            .filter(
                models.Conversation.user_id == user_id,
                models.Conversation.origin_trigger_id == trigger_id,
            )
            .count()
        )

    def start_janus_conversation(
        self, user_id: int, *, title: str, message: str, trigger_id: str, options: Sequence[str] = ()
    ) -> models.Conversation:
        """Starts a new, unread thread of ``user_id``'s main chat that opens with Janus's ``message`` (JAN-319).

        The owner is always the caller's ``user_id`` (the run's owner), never a
        model argument. Refuses, before writing anything, empty or overlong
        text, any URL, link to another site, or image, a second conversation
        from the same run (:data:`MAX_JANUS_CONVERSATIONS_PER_RUN`), and the
        owner's :data:`MAX_JANUS_CONVERSATIONS_PER_DAY`-plus-first within a
        rolling day. Deleting a conversation gives its slot back. ``options``
        are the answers offered as buttons; Skip is always there.
        """
        clean_title, clean_message, clean_options = self.check_janus_text(title, message, options)
        ChatThreadService(self.db).main_chat(user_id)  # created now if need be: that commits, and would end the lock
        self._lock_owner(user_id)
        since = datetime.now(UTC) - JANUS_CONVERSATION_WINDOW
        self._check_janus_limits(user_id, trigger_id, since, already_added=0)
        questions = [(clean_title, clean_options)]
        conversation = self._add_janus_conversation(user_id, clean_title, clean_message, trigger_id, questions)
        # Count again with the new row in place, now inside the write transaction: on SQLite the
        # insert holds the database's single write lock until the commit, so a concurrent start
        # for the same owner sees this row; the loser rolls back (JAN-319).
        try:
            self._check_janus_limits(user_id, trigger_id, since, already_added=1)
        except JanusConversationError:
            self.db.rollback()
            raise
        self.db.commit()
        self.db.refresh(conversation)
        return conversation

    @staticmethod
    def check_janus_text(title: str, message: str, options: Sequence[str] = ()) -> tuple[str, str, list[str]]:
        """The cleaned title, message and answers a run wants to show; refuses empty, overlong or linking text."""
        clean_title, clean_message = _clean_title(title), _clean_message(message)
        try:
            clean_options = chat_questions.clean_options(options)
        except UIBlockError as error:
            raise JanusConversationError(f"options are not usable: {error}") from error
        _refuse_external_references(clean_title, clean_message, *clean_options)
        return clean_title, clean_message, clean_options

    def start_digest(
        self, user_id: int, *, title: str, message: str, questions: Sequence[tuple[str, Sequence[str]]] = ()
    ) -> models.Conversation:
        """Opens a digest (a vacation's, or one of the day's notes) as a new, unread conversation (no commit).

        Janus's own code calls this once a day, for at most ten notes, so the limits on what a run may start
        do not apply; the
        ban on URLs, links to other sites and images does. ``questions`` are ``(title, answers)`` pairs, each
        with buttons of its own.
        """
        _refuse_external_references(title, message)
        return self._add_janus_conversation(user_id, title, message, None, questions)

    def _add_janus_conversation(
        self,
        user_id: int,
        title: str,
        message: str,
        trigger_id: str | None,
        questions: Sequence[tuple[str, Sequence[str]]],
    ) -> models.Conversation:
        opening = models.ConversationMessage(role=models.MessageRole.ASSISTANT, content=message)
        for question, options in questions:
            chat_questions.add_question(opening, question, options)
        return ChatThreadService(self.db).open_by_janus(user_id, title, opening, trigger_id=trigger_id)

    def _lock_owner(self, user_id: int) -> None:
        """Serializes concurrent Janus conversation starts for one owner (JAN-319).

        On PostgreSQL this takes a row lock on the owner (``SELECT ... FOR
        UPDATE``) held until the commit, so two transactions cannot both count
        the other's insert as absent. SQLite has no row locks and SQLAlchemy
        omits the clause there; its single database write lock, taken by the
        insert and held through the recount and the commit, serializes instead.
        """
        self.db.execute(owner_lock_statement(user_id))

    def _check_janus_limits(self, user_id: int, trigger_id: str, since: datetime, *, already_added: int) -> None:
        """Refuses a Janus conversation over the per-run or per-day limit, counting ``already_added`` pending rows."""
        if (
            self.count_janus_conversations_of_run(user_id, trigger_id) - already_added
            >= MAX_JANUS_CONVERSATIONS_PER_RUN
        ):
            raise JanusConversationError(
                f"this run has already started {MAX_JANUS_CONVERSATIONS_PER_RUN} conversation(s), the most one run may"
            )
        if self.count_janus_conversations_since(user_id, since) - already_added >= MAX_JANUS_CONVERSATIONS_PER_DAY:
            raise JanusConversationError(
                f"Janus has already started {MAX_JANUS_CONVERSATIONS_PER_DAY} conversations in the last day, "
                "the most allowed; put this in the run's result instead"
            )

    def delete_conversation_for_user(self, conversation_id: int, user_id: int) -> bool:
        """Deletes a conversation owned by ``user_id`` with its messages and files; ``False`` if missing or foreign.

        The image rows go with the conversation (ORM cascade); their files are
        removed once the delete is committed (JAN-253). Images that are artifacts stay.
        """
        conversation = self.get_conversation_for_user(conversation_id, user_id)
        if conversation is None:
            return False
        if conversation.is_main:
            raise MainChatError("the main chat cannot be deleted")
        artifacts.keep_images(self.db, conversation.id)
        image_paths = image_store.conversation_image_paths(self.db, conversation.id)
        attachments = chat_attachments.only_in(self.db, conversation.id)
        image_paths += [str(row.path) for row in attachments]
        # Its brain-selected toolsets (JAN-300) go too, so a reused id never inherits them.
        toolset_store.forget_task(self.db, user_id, f"chat-conversation-{conversation.id}")
        chat_approvals.delete_for_conversation(self.db, conversation.id)
        tool_undo.delete_for_conversation(self.db, conversation.id)
        runs = models.RuntimeTrigger  # a reused id must not inherit its runs either
        self.db.query(runs).filter(runs.conversation_id == conversation.id).update(
            {runs.conversation_id: None}, synchronize_session=False
        )
        self.db.delete(conversation)
        for row in attachments:
            self.db.delete(row)
        self.db.commit()
        image_store.delete_files(image_paths)
        return True

    def list_delegations_for_user(
        self,
        conversation_id: int,
        user_id: int,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[models.RuntimeDelegation], int] | None:
        """Returns one newest-first page of a conversation's delegated tasks and their total (JAN-208).

        ``None`` when the conversation is missing or owned by someone else, so
        the router answers both with the same 404. The delegation rows are also
        filtered on ``user_id`` as defense in depth. Delegations that outlived
        their lease are marked failed first, so a page never shows an orphaned
        run as still running.
        """
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if offset < 0:
            raise ValueError("offset must not be negative")
        if self.get_conversation_for_user(conversation_id, user_id) is None:
            return None
        delegation_service.expire_stale_delegations(self.db, user_id)
        query = self.db.query(models.RuntimeDelegation).filter(
            models.RuntimeDelegation.conversation_id == conversation_id,
            models.RuntimeDelegation.user_id == user_id,
        )
        total = query.count()
        rows = (
            query.order_by(models.RuntimeDelegation.created_at.desc(), models.RuntimeDelegation.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return rows, total
