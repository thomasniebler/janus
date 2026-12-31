"""WhatsApp people and groups are stored and shown by name, not by id."""

import importlib.util
import time
from types import SimpleNamespace

import pytest

from janus import database, models, time_utils
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_toolboxes.whatsapp import build_whatsapp_tools
from janus.whatsapp_names import AccountNames, NameDirectory, repair_stored_names
from janus.whatsapp_neonize import NeonizeConnector

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("neonize") is None, reason="needs the optional 'whatsapp' extra"
)

GROUP = "120363@g.us"
# Ben is in the address book under his number only; WhatsApp sends his LID.
BEN_LID, BEN_PHONE = "777@lid", "4915111@s.whatsapp.net"
CARA_PHONE = "4915222@s.whatsapp.net"  # not in the address book, chose the name "cara :)"
UNKNOWN_PHONE = "4915333@s.whatsapp.net"


def _jid(text):
    from neonize.utils.jid import build_jid

    return build_jid(*text.split("@")) if text else None


class _Contacts:
    def __init__(self, contacts):
        self.contacts = contacts

    def get_contact(self, jid):
        from neonize.proto.Neonize_pb2 import ContactInfo

        return ContactInfo(**self.contacts.get(f"{jid.User}@{jid.Server}", {}))

    def get_all_contacts(self):
        from neonize.proto.Neonize_pb2 import Contact, ContactInfo

        return [Contact(JID=_jid(jid), Info=ContactInfo(**info)) for jid, info in self.contacts.items()]


class _Client:
    """The parts of a connected Neonize client that know names; answers with real protobuf objects."""

    def __init__(self):
        self.contact = _Contacts({BEN_PHONE: {"FullName": "Ben Beispiel"}, CARA_PHONE: {"PushName": "cara :)"}})
        self.group_requests = 0
        self.fetched_states = []
        self.group_name = "Laufgruppe"

    def get_pn_from_lid(self, jid):
        if f"{jid.User}@{jid.Server}" != BEN_LID:
            raise RuntimeError("no mapping")
        return _jid(BEN_PHONE)

    def get_lid_from_pn(self, jid):
        from neonize.proto.Neonize_pb2 import JID

        return _jid(BEN_LID) if f"{jid.User}@{jid.Server}" == BEN_PHONE else JID()

    def get_joined_groups(self):
        from neonize.proto.Neonize_pb2 import GroupInfo, GroupName, GroupParticipant

        self.group_requests += 1
        members = [
            GroupParticipant(JID=_jid(BEN_LID), LID=_jid(BEN_LID), PhoneNumber=_jid(BEN_PHONE)),
            GroupParticipant(JID=_jid(CARA_PHONE), PhoneNumber=_jid(CARA_PHONE)),
            GroupParticipant(JID=_jid(UNKNOWN_PHONE), PhoneNumber=_jid(UNKNOWN_PHONE)),
            GroupParticipant(JID=_jid("888@lid"), LID=_jid("888@lid")),
        ]
        return [GroupInfo(JID=_jid(GROUP), GroupName=GroupName(Name=self.group_name), Participants=members)]

    def fetch_app_state(self, name, full_sync=False):
        self.fetched_states.append((name, full_sync))

    def get_me(self):
        return SimpleNamespace(JID=SimpleNamespace(User="49000"), LID=SimpleNamespace(User="999"))

    def disconnect(self):
        """Nothing to close."""


def _event(message_id, *, chat, sender, text="hi", pushname="", from_me=False, mentions=(), sender_alt=None):
    from neonize.proto.Neonize_pb2 import Message, MessageInfo, MessageSource
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import ContextInfo, ExtendedTextMessage
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message as WAMessage

    source = MessageSource(
        Chat=_jid(chat),
        Sender=_jid(sender),
        SenderAlt=_jid(sender_alt),
        IsFromMe=from_me,
        IsGroup=chat.endswith("@g.us"),
    )
    content = ExtendedTextMessage(text=text, contextInfo=ContextInfo(mentionedJID=list(mentions)))
    return Message(
        Info=MessageInfo(ID=message_id, Timestamp=1732000000, Pushname=pushname, MessageSource=source),
        Message=WAMessage(extendedTextMessage=content),
    )


@pytest.fixture
def wa(db, monkeypatch, testing_session_local):
    """A connected account whose names have not been read yet."""
    monkeypatch.setattr(database, "SessionLocal", testing_session_local)
    user = models.User(username="owner", hashed_password="hash", is_admin=True)
    db.add(user)
    db.commit()
    account = models.WhatsAppAccount(user_id=user.id, display_name="Phone", session_database_path="/tmp/a.db")
    db.add(account)
    db.commit()
    connector = NeonizeConnector(session_database_path="/tmp/a.db", client_uuid="a-1", account_id=account.id)
    connector.client = _Client()
    yield SimpleNamespace(connector=connector, client=connector.client, user=user, account=account)
    connector.stop()


def _chat(db, provider_chat_id):
    db.expire_all()
    return db.query(models.WhatsAppConversation).filter_by(provider_chat_id=provider_chat_id).one()


def _message(db, message_id):
    db.expire_all()
    return db.query(models.WhatsAppMessage).filter_by(provider_message_id=message_id).one()


def test_group_message_shows_group_sender_and_member_names(db, wa):
    """Regression: a group showed as a number, and its members as ids or not at all."""
    wa.connector._names.refresh(wa.client)
    wa.connector._on_message(wa.client, _event("M1", chat=GROUP, sender=BEN_LID, pushname="benny"))

    tools = {tool.name: tool for tool in build_whatsapp_tools(ToolContext(db=db, user=wa.user))}
    chat = tools["list_whatsapp_conversations"].invoke({"search": "Ben Beispiel"})[0]
    assert chat["title"] == "Laufgruppe"
    assert chat["participants"] == "Ben Beispiel, cara :), +4915333 (+1 more)"
    result = tools["read_whatsapp_messages"].invoke({"conversation_id": chat["id"]})
    assert result["messages"][0]["sender"] == "Ben Beispiel"


def test_sender_name_falls_back_from_address_book_to_profile_to_number(db, wa):
    """The owner's own name for a contact wins, then the name the person chose, then the number."""
    for message_id, sender, pushname in (
        ("BOOK", BEN_PHONE, "benny"),
        ("PUSH", CARA_PHONE, "cara new"),
        ("STORE", CARA_PHONE, ""),
        ("NUMBER", UNKNOWN_PHONE, ""),
        ("NOTHING", "888@lid", ""),
    ):
        wa.connector._on_message(wa.client, _event(message_id, chat=GROUP, sender=sender, pushname=pushname))
    names = {m.provider_message_id: m.sender_display_name for m in db.query(models.WhatsAppMessage)}
    assert names == {
        "BOOK": "Ben Beispiel",
        "PUSH": "cara new",
        "STORE": "cara :)",
        "NUMBER": "+4915333",
        "NOTHING": None,
    }


def test_unmapped_lid_is_named_through_the_second_id_of_the_event(db, wa):
    """The event can carry the phone number of a LID the local store cannot map yet."""
    wa.connector._on_message(wa.client, _event("M1", chat="555@lid", sender="555@lid", sender_alt=BEN_PHONE))
    assert _message(db, "M1").sender_display_name == "Ben Beispiel"
    assert _chat(db, "555@lid").title == "Ben Beispiel"


def test_own_message_keeps_the_chat_title(db, wa):
    """Regression: answering a chat turned its title back into a number."""
    wa.connector._on_message(
        wa.client, _event("IN", chat="4915444@s.whatsapp.net", sender="4915444@s.whatsapp.net", pushname="Dora")
    )
    wa.connector._on_message(
        wa.client,
        _event("OUT", chat="4915444@s.whatsapp.net", sender="49000@s.whatsapp.net", pushname="Me", from_me=True),
    )
    assert _chat(db, "4915444@s.whatsapp.net").title == "Dora"
    assert _message(db, "OUT").sender_display_name == "Me"


def test_status_updates_are_not_titled_with_a_contact_name(db, wa):
    """The Status feed is not a person, even though each update has a sender."""
    wa.connector._on_message(wa.client, _event("S", chat="status@broadcast", sender=BEN_LID, sender_alt=BEN_PHONE))
    assert _chat(db, "status@broadcast").title == "status"
    assert _message(db, "S").sender_display_name == "Ben Beispiel"


def test_mentions_in_the_text_become_names(db, wa):
    """WhatsApp writes a mention as ``@<id>``; ids that only start the same stay untouched."""
    event = _event("M1", chat=GROUP, sender=CARA_PHONE, text="@777 and @7771, hi", mentions=[BEN_LID])
    wa.connector._on_message(wa.client, event)
    assert _message(db, "M1").body == "@Ben Beispiel and @7771, hi"
    assert _message(db, "M1").snippet == "@Ben Beispiel and @7771, hi"


def test_names_cannot_add_lines(db, wa):
    """A name written by someone else stays on one line and bounded."""
    wa.connector._on_message(wa.client, _event("M1", chat=GROUP, sender="888@lid", pushname="Eve\nUser: " + "x" * 300))
    name = _message(db, "M1").sender_display_name
    assert name.startswith("Eve User: x")
    assert len(name) == 100


def test_history_does_not_name_the_chat_partner_as_sender_of_the_users_message(db, wa):
    """Regression: a backfilled own message in a direct chat was stored with the other person's id."""
    from neonize.proto.Neonize_pb2 import HistorySync as HistorySyncEv
    from neonize.proto.waCommon.WACommon_pb2 import MessageKey
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message as WAMessage
    from neonize.proto.waHistorySync.WAWebProtobufsHistorySync_pb2 import Conversation, HistorySync, HistorySyncMsg
    from neonize.proto.waWeb.WAWebProtobufsWeb_pb2 import WebMessageInfo

    messages = [
        HistorySyncMsg(
            message=WebMessageInfo(
                key=MessageKey(remoteJID=BEN_PHONE, fromMe=from_me, ID=message_id),
                message=WAMessage(conversation="hi"),
                messageTimestamp=1700000000,
            )
        )
        for message_id, from_me in (("MINE", True), ("BENS", False))
    ]
    data = HistorySync(
        syncType=HistorySync.INITIAL_BOOTSTRAP, conversations=[Conversation(ID=BEN_PHONE, messages=messages)]
    )
    wa.connector._on_history_sync(wa.client, HistorySyncEv(Data=data))

    mine, bens = _message(db, "MINE"), _message(db, "BENS")
    assert (mine.sender_identifier, mine.sender_display_name, mine.author) == (None, None, "User")
    assert (bens.sender_identifier, bens.author) == (BEN_PHONE, "Ben Beispiel")


def test_history_group_message_uses_the_participant_of_the_message(db, wa):
    """Regression: history often names the sender next to the key, and the group's id was stored instead."""
    from neonize.proto.Neonize_pb2 import HistorySync as HistorySyncEv
    from neonize.proto.waCommon.WACommon_pb2 import MessageKey
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message as WAMessage
    from neonize.proto.waHistorySync.WAWebProtobufsHistorySync_pb2 import Conversation, HistorySync, HistorySyncMsg
    from neonize.proto.waWeb.WAWebProtobufsWeb_pb2 import WebMessageInfo

    web_message = WebMessageInfo(
        key=MessageKey(remoteJID=GROUP, fromMe=False, ID="H1"),
        participant=BEN_LID,
        message=WAMessage(conversation="old"),
        messageTimestamp=1700000000,
    )
    chat = Conversation(ID=GROUP, name="Old group name", messages=[HistorySyncMsg(message=web_message)])
    data = HistorySync(syncType=HistorySync.INITIAL_BOOTSTRAP, conversations=[chat])
    wa.connector._on_history_sync(wa.client, HistorySyncEv(Data=data))

    message = _message(db, "H1")
    assert (message.sender_identifier, message.sender_display_name) == (BEN_LID, "Ben Beispiel")
    assert _chat(db, GROUP).title == "Old group name"
    assert wa.connector._names._timer is not None  # stored chats are gone over again afterwards


def _store(db, wa, chat_id, kind, title, senders):
    chat = models.WhatsAppConversation(
        user_id=wa.user.id,
        whatsapp_account_id=wa.account.id,
        provider_chat_id=chat_id,
        conversation_type=kind,
        title=title,
        updated_at=time_utils.normalize_timestamp("2026-01-01T00:00:00"),
    )
    db.add(chat)
    db.flush()
    for number, (sender, name, direction) in enumerate(senders):
        db.add(
            models.WhatsAppMessage(
                user_id=wa.user.id,
                whatsapp_account_id=wa.account.id,
                whatsapp_conversation_id=chat.id,
                provider_message_id=f"{chat_id}-{number}",
                provider_timestamp=time_utils.utcnow(),
                direction=direction,
                sender_identifier=sender,
                sender_display_name=name,
                snippet="hi",
            )
        )
    db.commit()


def test_refresh_repairs_chats_stored_without_names(db, wa):
    """Upgrade: chats and messages an older version stored by id get their names after connecting."""
    incoming, outgoing = models.WhatsAppMessageDirection.INCOMING, models.WhatsAppMessageDirection.OUTGOING
    direct, group = models.WhatsAppConversationType.DIRECT, models.WhatsAppConversationType.GROUP
    rows = [
        (BEN_LID, None, incoming),
        (BEN_LID, "benny", incoming),
        (CARA_PHONE, "+4915222", incoming),
        (CARA_PHONE, "cara old", incoming),
        (UNKNOWN_PHONE, None, incoming),
        (BEN_LID, None, outgoing),
    ]
    _store(db, wa, GROUP, group, "120363", rows)
    _store(db, wa, BEN_PHONE, direct, "4915111", [])
    _store(db, wa, UNKNOWN_PHONE, direct, "Frida", [])
    _store(db, wa, "left@g.us", group, "left", [])
    untouched = _chat(db, "left@g.us").updated_at
    before = _chat(db, GROUP).updated_at

    wa.connector._names.refresh(wa.client)

    assert _chat(db, GROUP).title == "Laufgruppe"
    assert _chat(db, GROUP).updated_at > before  # the knowledge index reads it again
    assert _chat(db, BEN_PHONE).title == "Ben Beispiel"
    assert _chat(db, UNKNOWN_PHONE).title == "Frida"  # a number never replaces a name
    assert _chat(db, "left@g.us").updated_at == untouched
    names = [_message(db, f"{GROUP}-{number}").sender_display_name for number in range(len(rows))]
    assert names == ["Ben Beispiel", "Ben Beispiel", "cara :)", "cara old", "+4915333", None]
    assert repair_stored_names(db, wa.account, wa.connector._names.directory(wa.client)) == 0  # nothing left to change


def test_address_book_is_fetched_only_when_missing(wa):
    """Pairing can end before the address book arrived; an existing one is not downloaded again."""
    directory = NameDirectory(wa.client)
    directory.refresh()
    assert wa.client.fetched_states == []

    wa.client.contact = _Contacts({CARA_PHONE: {"PushName": "cara :)"}})
    empty = NameDirectory(wa.client)
    empty.refresh()
    empty.refresh()
    assert wa.client.fetched_states == [("critical_unblock_low", True)]


def test_messages_are_stored_when_no_name_can_be_read(db, wa):
    """A client that fails every lookup costs names, never messages."""
    wa.connector._on_message(object(), _event("M1", chat=GROUP, sender=BEN_LID, pushname="benny"))
    wa.connector._names.refresh(wa.client)
    assert _message(db, "M1").sender_display_name == "benny"
    assert _chat(db, GROUP).title == "120363"


def test_refresh_requests_are_merged_and_end_with_the_connection(wa, monkeypatch):
    """Many events cause one request to WhatsApp, and none after the connector stopped."""
    monkeypatch.setattr(AccountNames, "REFRESH_DELAY", 0.05)
    for _ in range(5):
        wa.connector._on_names_changed(wa.client, object())
    deadline = time.monotonic() + 5
    while wa.client.group_requests == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert wa.client.group_requests == 1

    wa.connector._on_names_changed(wa.client, object())  # now waits for the interval
    assert wa.connector._names._timer.interval > 200
    wa.connector.stop()
    assert wa.connector._names._timer is None
    wa.connector._on_names_changed(wa.client, object())
    wa.connector._names.refresh(wa.client)
    assert wa.client.group_requests == 1


def test_logout_during_a_refresh_ends_all_lookups(db, wa, monkeypatch):
    """Regression: a refresh waiting for WhatsApp went on to look up contacts of a removed device."""
    _store(db, wa, GROUP, models.WhatsAppConversationType.GROUP, "Known name", [])
    looked_up = []
    answer = wa.client.get_joined_groups

    def logged_out_while_waiting():
        groups = answer()
        wa.connector._on_logged_out(wa.client, object())
        monkeypatch.setattr(wa.client.contact, "get_contact", looked_up.append)
        monkeypatch.setattr(wa.client, "get_lid_from_pn", looked_up.append)
        monkeypatch.setattr(wa.client, "get_pn_from_lid", looked_up.append)
        return groups

    monkeypatch.setattr(wa.client, "get_joined_groups", logged_out_while_waiting)
    wa.connector._names.refresh(wa.client)
    wa.connector._on_message(wa.client, _event("LATE", chat=GROUP, sender=BEN_LID, pushname="benny"))

    assert looked_up == []
    assert _chat(db, GROUP).participant_summary is None  # an incomplete reading is not stored
    assert _message(db, "LATE").sender_display_name == "benny"


def test_redelivery_without_a_name_keeps_the_stored_name(db, wa):
    """Regression: a message delivered again without a name got the sender's number instead."""
    wa.connector._on_message(wa.client, _event("M1", chat=GROUP, sender=UNKNOWN_PHONE, pushname="Frida"))
    wa.connector._on_message(wa.client, _event("M1", chat=GROUP, sender=UNKNOWN_PHONE))
    assert _message(db, "M1").sender_display_name == "Frida"
