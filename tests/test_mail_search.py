"""Search in the mailboxes themselves: Gmail, other IMAP servers and Outlook."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from email.message import EmailMessage
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from janus import delegation_service, models
from janus.agent_toolboxes.mail import build_mail_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.connectors.microsoft_graph import MicrosoftGraphClient
from janus.services import a2a_peer_service, mail_search


def _mail(subject, body, sent, message_id, *, subtype="plain"):
    message = EmailMessage()
    message["From"] = "Jörg Müller <jm@example.com>"
    message["To"] = "me@example.com"
    message["Subject"] = subject
    message["Date"] = sent
    message["Message-ID"] = message_id
    message.set_content(body, subtype=subtype)
    return message.as_bytes()


class _FakeImap:
    """An IMAP server: ``folders`` maps a name to (flags, {uid: raw message})."""

    def __init__(self, folders, *, gmail=False, drafts=()):
        self.folders, self.gmail, self.drafts = folders, gmail, set(drafts)
        self.current, self.searches, self.selected = None, [], []
        self.broken: set[str] = set()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return None

    def has_capability(self, name):
        return self.gmail and name == "X-GM-EXT-1"

    def list_folders(self):
        return [(flags, b"/", name) for name, (flags, _) in self.folders.items()]

    def select_folder(self, name, readonly=False):
        assert readonly, "a search must not change anything on the server"
        if name in self.broken:
            raise mail_search.IMAPClient.Error("select failed: no access")
        self.current = name
        self.selected.append(name)
        return {b"UIDVALIDITY": 7}

    def search(self, criteria, charset=None):
        self.searches.append((criteria, charset))
        return list(self.folders[self.current][1])

    def gmail_search(self, query):
        self.searches.append(query)
        return list(self.folders[self.current][1])

    def fetch(self, uids, parts):
        whole = parts[0].startswith(b"BODY.PEEK[]")
        key = b"BODY[]<0>" if whole else b"BODY[HEADER.FIELDS (DATE FROM SUBJECT MESSAGE-ID)]"
        messages = self.folders[self.current][1]
        return {
            uid: {
                key: messages[uid],
                b"FLAGS": (b"\\Draft",) if uid in self.drafts else (),
                b"INTERNALDATE": datetime(2020, 1, 1, tzinfo=UTC),
            }
            for uid in uids
            if uid in messages
        }


def _user(db, name="olive"):
    user = models.User(username=name, hashed_password="x")
    db.add(user)
    db.flush()
    return user


def _account(db, user, address="me@example.com", **values):
    account = models.EmailAccount(
        user_id=user.id, name=address, email=address, username=address, imap_server="imap.example.com", **values
    )
    db.add(account)
    db.commit()
    return account


def _use_imap(monkeypatch, servers):
    """Connect each address to its fake server; an exception instead of a server is raised."""

    def connect(account):
        server = servers[account.email]
        if isinstance(server, Exception):
            raise server
        return server

    monkeypatch.setattr(mail_search, "_connect", connect)


def _tools(db, user, **options):
    return {tool.name: tool for tool in build_mail_tools(ToolContext(db=db, user=user), **options)}


OLD = _mail("Rechnung für März", "Die Prüfung der Telekom", "Mon, 02 Mar 2015 10:00:00 +0100", "<old@x>")


def test_search_finds_old_mail_janus_never_stored_and_opens_it(db, monkeypatch):
    """The original failure: mail from before the first sync, outside the inbox, was not found."""
    user = _user(db)
    account = _account(db, user)
    server = _FakeImap(
        {
            "Archive": ((), {4: OLD}),
            "INBOX": ((), {9: OLD}),
            "Parent": ((b"\\Noselect",), {}),
            "Deleted": ((b"\\Trash",), {1: OLD}),
            "Papierkorb/2015": ((), {1: OLD}),
        }
    )
    _use_imap(monkeypatch, {account.email: server})
    tools = _tools(db, user)

    answer = tools["search_emails"].invoke({"query": "Prüfung Telekom"})

    assert answer["not_searched"] == []
    (hit,) = answer["emails"]  # the copy in the archive is the same message
    assert hit["subject"] == "Rechnung für März"
    assert hit["sender"] == "jm@example.com"
    assert hit["snippet"] == "Die Prüfung der Telekom"
    assert hit["received_at"].startswith("2015-03-02T09:00:00")
    assert server.searches[0] == (["TEXT", "prüfung", "TEXT", "telekom"], "UTF-8")
    assert set(server.selected) == {"INBOX", "Archive"}
    assert db.query(models.EmailRecord).count() == 0

    opened = tools["read_mailbox_email"].invoke({"ref": hit["ref"]})
    assert opened["body"] == "Die Prüfung der Telekom"
    assert opened["to"] == ["me@example.com"]


def test_gmail_searches_all_mail_with_gmails_own_search(db, monkeypatch):
    """Gmail gets one search over All Mail; drafts are left out and operators are defused."""
    user = _user(db)
    account = _account(db, user)
    server = _FakeImap(
        {"INBOX": ((), {}), "[Gmail]/Alle Nachrichten": ((b"\\All",), {1: OLD, 2: OLD})}, gmail=True, drafts=[2]
    )
    _use_imap(monkeypatch, {account.email: server})

    answer = _tools(db, user)["search_emails"].invoke(
        {"query": 'from:Telekom OR "x"', "start_at": "2015-03-01T00:00:00Z", "end_at": "2015-04-01T00:00:00Z"}
    )

    assert server.searches == ["from telekom or x after:1425167999 before:1427846401"]
    assert [hit["folder"] for hit in answer["emails"]] == ["[Gmail]/Alle Nachrichten"]
    assert answer["emails"][0]["ref"].split(":")[2] == "1"


def test_the_time_window_is_exact_although_imap_compares_days(db, monkeypatch):
    """The server gets a wider day window, and hits outside the asked one are dropped."""
    user = _user(db)
    account = _account(db, user)
    late = _mail("late", "x", "Mon, 02 Mar 2015 23:30:00 -0500", "<late@x>")
    server = _FakeImap({"INBOX": ((), {1: OLD, 2: late})})
    _use_imap(monkeypatch, {account.email: server})

    answer = _tools(db, user)["search_emails"].invoke(
        {"start_at": "2015-03-03T00:00:00Z", "end_at": "2015-03-04T00:00:00Z"}
    )

    assert server.searches == [(["SENTSINCE", date(2015, 3, 2), "SENTBEFORE", date(2015, 3, 6)], None)]
    assert [hit["subject"] for hit in answer["emails"]] == ["late"]


def test_newer_mail_outside_the_window_does_not_crowd_out_older_hits(db, monkeypatch):
    """More than one batch of hits just after the window must not hide the one inside it."""
    user = _user(db)
    account = _account(db, user)
    newer = _mail("newer", "x", "Tue, 03 Mar 2015 10:00:00 +0000", "<n@x>")
    server = _FakeImap({"INBOX": ((), {1: OLD, **dict.fromkeys(range(2, 252), newer)})})
    _use_imap(monkeypatch, {account.email: server})

    answer = _tools(db, user)["search_emails"].invoke(
        {"start_at": "2015-03-02T00:00:00Z", "end_at": "2015-03-03T00:00:00Z"}
    )

    assert [hit["subject"] for hit in answer["emails"]] == ["Rechnung für März"]


def test_a_stored_mail_keeps_its_id_and_priority(db, monkeypatch):
    """A mailbox hit that Janus has stored is answered once, as the stored email."""
    user = _user(db)
    account = _account(db, user)
    row = models.EmailRecord(
        account_id=account.id,
        message_id="<old@x>",
        subject="Rechnung",
        sender="jm@example.com",
        snippet="",
        priority=models.Priority.IMPORTANT,
        received_at=datetime(2015, 3, 2, 9, 0),
    )
    db.add(row)
    db.commit()
    _use_imap(monkeypatch, {account.email: _FakeImap({"INBOX": ((), {1: OLD})})})

    answer = _tools(db, user)["search_emails"].invoke({"query": "telekom"})

    assert [(hit["id"], hit["priority"]) for hit in answer["emails"]] == [(row.id, "important")]


def test_one_unreachable_mailbox_is_named_and_the_others_still_answer(db, monkeypatch):
    """A failure is never silent, and switched-off mailboxes are not asked."""
    user = _user(db)
    good, bad = _account(db, user), _account(db, user, "bad@example.com")
    _account(db, user, "off@example.com", is_active=False)
    server = _FakeImap({"INBOX": ((), {1: OLD}), "Shared": ((), {})})
    server.broken = {"Shared"}
    _use_imap(monkeypatch, {good.email: server, bad.email: OSError("connection refused")})

    answer = _tools(db, user)["search_emails"].invoke({"query": "telekom"})

    assert len(answer["emails"]) == 1
    assert answer["not_searched"] == [
        {"mailbox": "me@example.com", "reason": "1 of 2 folders not searched: Shared"},
        {"mailbox": "bad@example.com", "reason": "connection refused"},
    ]


def test_a_mailbox_that_does_not_answer_in_time_is_named(db, monkeypatch):
    """A hanging server does not hold up the answer."""
    import threading

    user = _user(db)
    account = _account(db, user)
    release = threading.Event()
    monkeypatch.setattr(mail_search, "_SEARCH_DEADLINE_SECONDS", 0.05)
    monkeypatch.setattr(mail_search, "_search_imap", lambda *_args: (release.wait(5), ([], None))[1])

    outcome = mail_search.search_mailboxes(db, user.id, mail_search.build_query("x", None, None, 5))
    release.set()

    assert outcome.problems == [{"mailbox": account.email, "reason": "the mailbox did not answer in time"}]


def test_read_refuses_foreign_stale_and_malformed_refs(db, monkeypatch):
    """A ref opens only the user's own active mailbox, and only the message it was made for."""
    user, other = _user(db), _user(db, "bob")
    mine, foreign = _account(db, user), _account(db, other, "bob@example.com")
    server = _FakeImap({"INBOX": ((), {1: OLD})})
    _use_imap(monkeypatch, {mine.email: server, foreign.email: server})

    assert mail_search.read_message(db, user.id, f"{mine.id}:7:1:INBOX")["subject"] == "Rechnung für März"
    with pytest.raises(ValueError, match="not found"):
        mail_search.read_message(db, user.id, f"{foreign.id}:7:1:INBOX")
    for gone in ("6:1", "7:2"):  # the folder was rebuilt; the message was deleted
        with pytest.raises(ValueError, match="no longer there"):
            mail_search.read_message(db, user.id, f"{mine.id}:{gone}:INBOX")
    for malformed in ("", "x", f"{mine.id}", f"{mine.id}:7:1", f"{mine.id}:graph:abc"):
        with pytest.raises(ValueError, match="ref must be one"):
            mail_search.read_message(db, user.id, malformed)


def test_html_only_mail_is_read_as_text(db, monkeypatch):
    """HTML mail has no plain part; hidden text never reaches the model."""
    user = _user(db)
    account = _account(db, user)
    body = '<p>Hallo <b>Welt</b></p><div style="display:none">secret</div>'
    raw = _mail("html", body, "Mon, 02 Mar 2015 10:00:00 +0100", "<h@x>", subtype="html")
    _use_imap(monkeypatch, {account.email: _FakeImap({"INBOX": ((), {1: raw})})})

    assert mail_search.read_message(db, user.id, f"{account.id}:7:1:INBOX")["body"] == "Hallo Welt"


def test_a_query_without_any_word_is_refused():
    """Punctuation alone must not turn into "everything"."""
    with pytest.raises(ValueError, match="at least one word"):
        mail_search.build_query('":*"', None, None, 5)


def _graph_item(number, received, **values):
    return {
        "id": f"g{number}",
        "internetMessageId": f"<g{number}@x>",
        "subject": f"Mail {number}",
        "from": {"emailAddress": {"address": "a@b.c"}},
        "receivedDateTime": received,
        "bodyPreview": "Vorschau",
        "parentFolderId": "archive",
        **values,
    }


def _graph(pages, requests):
    def handle(request):
        requests.append(request)
        path = urlparse(str(request.url)).path
        if "/mailFolders/" in path:
            return httpx.Response(200, json={"id": path.rsplit("/", 1)[1]})
        return httpx.Response(200, content=json.dumps(pages.pop(0)))

    return MicrosoftGraphClient(lambda: "token", transport=httpx.MockTransport(handle))


def test_outlook_is_searched_in_all_folders(db, monkeypatch):
    """Outlook hits come from the whole mailbox; the window is applied here and paging stops at its start."""
    user = _user(db)
    account = _account(db, user, "me@outlook.com", auth_type="microsoft")
    requests: list[httpx.Request] = []
    pages = [
        {
            "value": [
                _graph_item(1, "2016-05-01T10:00:00Z"),
                _graph_item(2, "2015-05-01T10:00:00Z"),
                _graph_item(3, "2015-04-01T10:00:00Z", parentFolderId="deleteditems"),
                _graph_item(4, "2015-04-01T10:00:00Z", isDraft=True),
            ],
            "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/messages?$skiptoken=2",
        },
        {
            "value": [_graph_item(5, "2015-03-01T10:00:00Z"), _graph_item(6, "2014-01-01T10:00:00Z")],
            "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/messages?$skiptoken=3",
        },
    ]
    monkeypatch.setattr(mail_search.graph_mail_service, "read_client", lambda _account: _graph(pages, requests))

    answer = _tools(db, user)["search_emails"].invoke(
        {"query": "Telekom: Rechnung", "start_at": "2015-01-01T00:00:00Z", "end_at": "2016-01-01T00:00:00Z"}
    )

    assert answer["not_searched"] == []
    assert [hit["ref"] for hit in answer["emails"]] == [f"{account.id}:graph:g2", f"{account.id}:graph:g5"]
    first = parse_qs(requests[2].url.query.decode())
    assert first["$search"] == ['"telekom rechnung AND received>=12/31/2014 AND received<=01/02/2016"']
    assert "$filter" not in first and "$orderby" not in first


@pytest.mark.parametrize("first", [{"value": []}, None])
def test_outlook_falls_back_when_the_dates_do_not_work_in_the_search(first):
    """A mailbox that rejects or ignores the date terms still gets the plain search."""
    requests: list[httpx.Request] = []

    def handle(request):
        requests.append(request)
        search = parse_qs(request.url.query.decode()).get("$search", [""])[0]
        if "/mailFolders/" in str(request.url):
            return httpx.Response(200, json={"id": "x"})
        if "received" in search:
            return httpx.Response(200, json=first) if first else httpx.Response(400, json={"error": {"code": "bad"}})
        return httpx.Response(200, json={"value": [_graph_item(1, "2015-05-01T10:00:00Z")]})

    client = MicrosoftGraphClient(lambda: "token", transport=httpx.MockTransport(handle))
    found = client.search_mailbox("telekom", start=datetime(2015, 1, 1, tzinfo=UTC))

    assert [item["id"] for item in found] == ["g1"]
    assert parse_qs(requests[-1].url.query.decode())["$search"] == ['"telekom"']


def test_outlook_without_words_filters_by_time_and_opens_a_hit(db, monkeypatch):
    """A pure time window uses Graph's filter; reading goes through the message id."""
    user = _user(db)
    account = _account(db, user, "me@outlook.com", auth_type="microsoft")
    requests: list[httpx.Request] = []
    detail = _graph_item(1, "2015-05-01T10:00:00Z", body={"content": "Ganzer Text"}, toRecipients=[])
    pages = [{"value": [_graph_item(1, "2015-05-01T10:00:00Z")]}, detail]
    monkeypatch.setattr(mail_search.graph_mail_service, "read_client", lambda _account: _graph(pages, requests))
    tools = _tools(db, user)

    answer = tools["search_emails"].invoke({"start_at": "2015-01-01T00:00:00Z", "end_at": "2016-01-01T00:00:00Z"})
    opened = tools["read_mailbox_email"].invoke({"ref": answer["emails"][0]["ref"]})

    assert parse_qs(requests[2].url.query.decode())["$filter"] == [
        "receivedDateTime ge 2015-01-01T00:00:00Z and receivedDateTime lt 2016-01-01T00:00:00Z"
    ]
    assert opened["account_id"] == account.id
    assert opened["body"] == "Ganzer Text"


@pytest.mark.parametrize(("tier", "restricted"), [("pointer", True), ("full", False)])
def test_a_colleagues_janus_keeps_to_stored_mail(db, tier, restricted):
    """Only a peer with full answers (the owner's own instance) reaches the mailboxes themselves."""
    user = _user(db)
    peer = models.A2APeer(user_id=user.id, name="peer", secret_hash="h", secret_prefix="p", auto_tier=tier)
    db.add(peer)
    db.commit()
    record = delegation_service.create_delegation(
        db,
        owner_id=user.id,
        parent_task_id=a2a_peer_service.task_parent_id(peer.id),
        objective="question",
        requested_tool_ids=["mail"],
        allowed_tool_ids=["mail"],
    )

    assert a2a_peer_service.asked_by_restricted_peer(db, record.child_task_id) is restricted
    assert a2a_peer_service.asked_by_restricted_peer(db, "some-chat") is False
    assert "read_mailbox_email" not in _tools(db, user, search_mailboxes=False)
