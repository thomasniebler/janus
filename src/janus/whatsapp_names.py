"""Readable names for WhatsApp people and groups.

WhatsApp events mostly carry ids: a phone number, an anonymous LID
(``123@lid``), or a group id. The names live elsewhere: the phone's address
book and the names people chose for themselves in Neonize's contact store,
group names and members behind one request to WhatsApp.

:class:`NameDirectory` looks them up for one connected account.
``whatsapp_neonize.NeonizeConnector`` holds one through :class:`AccountNames`: :meth:`NameDirectory.enrich`
names each arriving message, and :func:`repair_stored_names` corrects what was
stored before a name was known.

Contact lookups read Neonize's local store and are safe in an event handler.
:meth:`NameDirectory.refresh` asks WhatsApp and belongs in a background thread.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from janus import database, models, time_utils
from janus.whatsapp_translate import NeonizeConversationPayload, NeonizeMessagePayload

logger = logging.getLogger(__name__)

#: Longest name kept; names are written by other people.
MAX_NAME_CHARS = 100
#: Most group members named in one conversation's participant summary.
MAX_PARTICIPANTS = 100

_PHONE_SERVER = "s.whatsapp.net"
_LID_SERVER = "lid"
#: The app-state collection that holds the phone's address book.
_ADDRESS_BOOK_STATE = "critical_unblock_low"


@dataclass(frozen=True)
class PersonName:
    """What one person is called, and how good that name is.

    ``saved`` is the owner's own address-book name and beats every other;
    ``profile`` is the name the person chose; ``phone`` is only their number.
    """

    text: str
    kind: str


@dataclass(frozen=True)
class GroupNames:
    """A group's name and the names of its members."""

    title: str
    participants: str | None


def _clean(name: str | None) -> str:
    """One line, bounded: a name must not be able to imitate further lines of a chat."""
    return " ".join((name or "").split())[:MAX_NAME_CHARS]


def _split_jid(jid: str | None) -> tuple[str, str]:
    """User and server of a JID string without its device part: ``49123:4@lid`` -> ``("49123", "lid")``."""
    user, _, server = (jid or "").partition("@")
    return user.split(":", 1)[0].split(".", 1)[0], server


def _jid_string(jid: Any) -> str | None:
    """A Neonize JID as ``user@server``, or ``None`` when it is empty."""
    return f"{jid.User}@{jid.Server}" if jid.User and jid.Server else None


def _is_person(jid: str | None) -> bool:
    """Whether the id is a person's, not a group's, a broadcast list's or a channel's."""
    return _split_jid(jid)[1] in (_PHONE_SERVER, _LID_SERVER)


def phone_label(jid: str | None) -> str | None:
    """``+49123`` for a phone-number JID; ``None`` for everything else."""
    user, server = _split_jid(jid)
    return f"+{user}" if server == _PHONE_SERVER and user.isdigit() else None


class NameDirectory:
    """Looks up names through one connected Neonize client; every failure just means "no name"."""

    def __init__(self, client: Any) -> None:
        """Bind the directory to a client; call :meth:`refresh` to learn group names."""
        self._client = client
        self._address_book_requested = False
        self._lookup_lock = threading.Lock()
        self._closed = False
        self.groups: dict[str, GroupNames] = {}

    def close(self) -> None:
        """Make every later lookup answer "no name"; waits for a local lookup that is running.

        Neonize crashes the whole process on a contact lookup in a store whose
        device is gone, so none may start once the connection has ended.
        """
        with self._lookup_lock:
            self._closed = True

    def person(self, jid: str | None, alternate: str | None = None) -> PersonName | None:
        """Return the best known name of a person.

        WhatsApp files one person under a phone number and a LID, and a name may
        be stored under only one of them, so both are tried. ``alternate`` is the
        second id when the caller already knows it.
        """
        if not _is_person(jid):
            return None
        ids = [candidate for candidate in (jid, alternate) if candidate and _is_person(candidate)]
        if len(ids) == 1 and (other := self._other_id(ids[0])):
            ids.append(other)
        contacts = [contact for contact in map(self._contact, ids) if contact is not None]
        for kind, fields in (("saved", ("FullName", "FirstName")), ("profile", ("PushName", "BusinessName"))):
            for contact in contacts:
                for field in fields:
                    if text := _clean(getattr(contact, field, "")):
                        return PersonName(text, kind)
        phone = next(filter(None, map(phone_label, ids)), None)
        return PersonName(phone, "phone") if phone else None

    def number(self, jid: str | None) -> str | None:
        """Return the person's phone number as :meth:`person` shows it when no name is known."""
        return phone_label(jid) or phone_label(self._other_id(jid) if jid else None)

    def _contact(self, jid: str) -> Any | None:
        try:
            from neonize.utils.jid import build_jid

            with self._lookup_lock:
                return None if self._closed else self._client.contact.get_contact(build_jid(*_split_jid(jid)))
        except Exception:
            return None

    def _other_id(self, jid: str) -> str | None:
        """The person's phone-number JID for a LID, and the other way round."""
        user, server = _split_jid(jid)
        try:
            from neonize.utils.jid import build_jid

            with self._lookup_lock:
                if self._closed:
                    return None
                lookup = self._client.get_pn_from_lid if server == _LID_SERVER else self._client.get_lid_from_pn
                return _jid_string(lookup(build_jid(user, server)))
        except Exception:
            return None

    def refresh(self) -> None:
        """Ask WhatsApp for group names and members, and for the address book when none is stored yet."""
        self._ensure_address_book()
        if self._closed:
            return
        try:
            groups = self._client.get_joined_groups()
        except Exception as exc:
            logger.warning("Could not read WhatsApp group names: %s", exc)
            return
        named: dict[str, GroupNames] = {}
        for group in groups:
            chat_id, title = _jid_string(group.JID), _clean(group.GroupName.Name)
            if chat_id and title:
                named[chat_id] = GroupNames(title, self._participants(group.Participants))
        if not self._closed:  # otherwise the last members were read without their names
            self.groups.update(named)

    def _ensure_address_book(self) -> None:
        """Download the address book once if it is missing: pairing can end before WhatsApp has sent it."""
        if self._address_book_requested:
            return
        try:
            with self._lookup_lock:
                if self._closed:
                    return
                contacts = self._client.contact.get_all_contacts()
            if not any(contact.Info.FullName or contact.Info.FirstName for contact in contacts):
                self._client.fetch_app_state(_ADDRESS_BOOK_STATE, full_sync=True)
            self._address_book_requested = True
        except Exception as exc:
            logger.warning("Could not read the WhatsApp address book: %s", exc)

    def _participants(self, members: Any) -> str | None:
        names: list[str] = []
        for member in members[:MAX_PARTICIPANTS]:
            ids = [jid for jid in map(_jid_string, (member.PhoneNumber, member.LID, member.JID)) if jid]
            # JID repeats one of the other two; keep the two distinct ids.
            distinct = list(dict.fromkeys(ids))[:2]
            person = self.person(*distinct) if distinct else None
            text = person.text if person else _clean(member.DisplayName)
            if text:
                names.append(text)
        if not names:
            return None
        hidden = len(members) - len(names)
        return ", ".join(names) + (f" (+{hidden} more)" if hidden else "")

    def enrich(
        self, conversation: NeonizeConversationPayload, message: NeonizeMessagePayload
    ) -> tuple[NeonizeConversationPayload, NeonizeMessagePayload]:
        """Return both payloads with the names this directory knows."""
        return self._enrich_conversation(conversation, message), self._enrich_message(message)

    def _enrich_conversation(
        self, conversation: NeonizeConversationPayload, message: NeonizeMessagePayload
    ) -> NeonizeConversationPayload:
        if conversation.conversation_type == models.WhatsAppConversationType.GROUP:
            group = self.groups.get(conversation.provider_chat_id)
            if group is None:
                return conversation
            return replace(conversation, title=group.title, title_known=True, participant_summary=group.participants)
        # In a direct chat the message's other id is the chat partner's.
        person = self.person(conversation.provider_chat_id, message.alternate_identifier)
        if person is None or (conversation.title_known and person.kind != "saved"):
            return conversation
        return replace(conversation, title=person.text, title_known=person.kind != "phone")

    def _enrich_message(self, message: NeonizeMessagePayload) -> NeonizeMessagePayload:
        name, known = _clean(message.sender_display_name) or None, True
        if message.direction == models.WhatsAppMessageDirection.INCOMING:
            person = self.person(message.sender_identifier, message.alternate_identifier)
            if person is not None and (person.kind == "saved" or not name):
                name, known = person.text, person.kind != "phone"
        body, snippet = message.body, message.snippet
        if body:
            for jid in message.mentioned_ids:
                mentioned = self.person(jid)
                if mentioned is not None:
                    # A function as replacement: the name is not a regex template.
                    body = re.sub(
                        rf"@{re.escape(_split_jid(jid)[0])}(?!\d)", lambda _, to=mentioned: f"@{to.text}", body
                    )
            if body != message.body:
                snippet = body[:100]
        return replace(message, sender_display_name=name, sender_name_known=known, body=body, snippet=snippet)


def repair_stored_names(db: Session, account: models.WhatsAppAccount, directory: NameDirectory) -> int:
    """Give the account's stored chats and senders their names; returns how many chats changed.

    A name already stored is replaced only by an address-book name or a group's
    current name, so a number never overwrites a name.
    """
    changed = 0
    chats = db.query(models.WhatsAppConversation).filter(models.WhatsAppConversation.whatsapp_account_id == account.id)
    for chat in chats.all():
        renamed = _repair_title(chat, directory)
        if _repair_senders(db, chat, directory) or renamed:
            # The knowledge index rebuilds a chat's text when this moves.
            chat.updated_at = time_utils.utcnow()
            changed += 1
        db.commit()  # per chat: a large history must not hold the write lock
    return changed


def _repair_title(chat: models.WhatsAppConversation, directory: NameDirectory) -> bool:
    before = (chat.title, chat.participant_summary)
    if chat.conversation_type == models.WhatsAppConversationType.GROUP:
        if group := directory.groups.get(chat.provider_chat_id):
            chat.title = group.title
            chat.participant_summary = group.participants or chat.participant_summary
    elif person := directory.person(chat.provider_chat_id):
        placeholder = chat.title in {_split_jid(chat.provider_chat_id)[0], directory.number(chat.provider_chat_id)}
        if person.kind == "saved" or placeholder:
            chat.title = person.text
    return before != (chat.title, chat.participant_summary)


def _repair_senders(db: Session, chat: models.WhatsAppConversation, directory: NameDirectory) -> bool:
    message = models.WhatsAppMessage
    incoming = db.query(message).filter(
        message.whatsapp_conversation_id == chat.id,
        message.direction == models.WhatsAppMessageDirection.INCOMING,
    )
    updated = 0
    for (sender,) in incoming.with_entities(message.sender_identifier).distinct().all():
        person = directory.person(sender)
        if person is None:
            continue
        rows = incoming.filter(message.sender_identifier == sender)
        missing = message.sender_display_name.is_(None)
        if person.kind == "saved":
            rows = rows.filter(or_(missing, message.sender_display_name != person.text))
        elif person.kind == "profile":
            number = directory.number(sender)
            rows = rows.filter(or_(missing, message.sender_display_name == number) if number else missing)
        else:
            rows = rows.filter(missing)
        updated += rows.update({message.sender_display_name: person.text}, synchronize_session=False)
    return updated > 0


class AccountNames:
    """One connector's name directory, and the background thread that keeps it and the stored names current."""

    #: Seconds before names are read after an event asks for it, and between two reads.
    REFRESH_DELAY = 5.0
    REFRESH_INTERVAL = 300.0

    def __init__(self, account_id: int | None) -> None:
        """Start idle; ``account_id`` is ``None`` for a pairing connector, which never reads names."""
        self._account_id = account_id
        self._directory: NameDirectory | None = None
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._refreshed_at: float | None = None
        self._stopped = False

    def directory(self, client: Any) -> NameDirectory:
        """Return the directory of the connector's client."""
        if self._directory is None:
            self._directory = NameDirectory(client)
            if self._stopped:
                self._directory.close()
        return self._directory

    def schedule_refresh(self, client: Any) -> None:
        """Read the names again soon, in a background thread; requests while one is planned are merged.

        The first one runs shortly after connecting, further ones at most every
        ``REFRESH_INTERVAL`` seconds, because WhatsApp limits these requests.
        """
        with self._lock:
            if self._stopped or self._account_id is None or self._timer is not None:
                return
            delay = self.REFRESH_DELAY
            if self._refreshed_at is not None:
                delay = max(delay, self._refreshed_at + self.REFRESH_INTERVAL - time.monotonic())
            self._timer = threading.Timer(delay, self.refresh, args=(client,))
            self._timer.daemon = True
            self._timer.start()

    def stop(self) -> None:
        """End for good: the connection is over, so nothing may ask the client any more."""
        with self._lock:
            self._stopped = True
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        if self._directory is not None:
            self._directory.close()

    def refresh(self, client: Any) -> None:
        """Read group and contact names, then correct the chats and senders already stored."""
        with self._lock:
            if self._stopped:
                return
            self._timer = None
            self._refreshed_at = time.monotonic()
        directory = self.directory(client)
        directory.refresh()
        if self._stopped:  # what was read last may lack names
            return
        db = database.SessionLocal()
        try:
            account = db.query(models.WhatsAppAccount).filter(models.WhatsAppAccount.id == self._account_id).first()
            if account is not None and account.is_enabled:
                repair_stored_names(db, account, directory)
        except Exception as exc:
            db.rollback()
            logger.warning("Failed to update WhatsApp names for account %s: %s", self._account_id, exc)
        finally:
            db.close()
