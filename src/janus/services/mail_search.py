"""Search in the connected mailboxes themselves, beyond the mail Janus has stored.

Janus stores only a bounded first sync plus new inbox mail. A search here asks each of the user's active
mailboxes instead: Gmail and other IMAP servers over a short-lived read-only connection, Outlook over Graph.
It covers every folder except spam, trash and drafts, changes nothing on the server and stores nothing.
A found message is named by a ``ref`` (account and server-side id) that :func:`read_message` resolves again.
"""

from __future__ import annotations

import contextlib
import email
import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email import utils as email_utils
from email.header import decode_header, make_header
from email.message import Message
from typing import Any

from imapclient import IMAPClient
from sqlalchemy.orm import Session

from janus import event_logger, models
from janus.connectors.microsoft_graph import html_to_text
from janus.mail import graph_mail_service, imap_service
from janus.services import oauth_connection_service
from janus.services.email_service import EmailService

logger = logging.getLogger(__name__)

MAX_RESULTS = 50
MAX_BODY_CHARS = 20_000
_SOCKET_TIMEOUT_SECONDS = 10
#: An IMAP search starts no further folder after this long and reports what it left out.
_FOLDER_BUDGET_SECONDS = 20.0
#: How long the caller waits for all mailboxes, which are searched at the same time.
_SEARCH_DEADLINE_SECONDS = 35.0
#: Newest hits per folder whose headers are read at once, so that they can be ordered by their real date.
_CANDIDATES_PER_FOLDER = 100
_MAX_BATCHES = 10
_SNIPPET_BYTES = 32_768
_SNIPPET_CHARS = 200
_MESSAGE_BYTES = 2_000_000
_GRAPH_REF = "graph"
_HEADERS = b"BODY.PEEK[HEADER.FIELDS (DATE FROM SUBJECT MESSAGE-ID)]"
_WORD = re.compile(r"[\w@.+'&/-]+")
_SKIPPED_FLAGS = {b"\\noselect", b"\\nonexistent", b"\\junk", b"\\trash", b"\\drafts", b"\\all", b"\\flagged"}
#: For servers that do not mark their special folders.
_SKIPPED_NAMES = {
    "spam",
    "junk",
    "junk e-mail",
    "junk email",
    "trash",
    "deleted",
    "deleted items",
    "deleted messages",
    "drafts",
    "papierkorb",
    "gelöscht",
    "gelöschte elemente",
    "gelöschte objekte",
    "entwürfe",
}


@dataclass(frozen=True)
class MailQuery:
    """What to look for: words that must all occur, and a UTC window (start included, end not)."""

    words: tuple[str, ...]
    start: datetime | None
    end: datetime | None
    limit: int

    def covers(self, moment: datetime) -> bool:
        """Whether ``moment`` lies in the window."""
        return (self.start is None or moment >= self.start) and (self.end is None or moment < self.end)


@dataclass(frozen=True)
class MailHit:
    """One message found in a mailbox."""

    ref: str
    account_id: int
    mailbox: str
    folder: str | None
    message_id: str | None
    sender: str
    subject: str
    snippet: str
    received_at: datetime


@dataclass(frozen=True)
class SearchOutcome:
    """The hits of all mailboxes, newest first, and which mailboxes were not (fully) searched and why."""

    hits: list[MailHit]
    problems: list[dict[str, str]]


def build_query(text: str, start: datetime | None, end: datetime | None, limit: int) -> MailQuery:
    """Turns free text into plain lower-case words, so no provider reads search operators out of it.

    Raises:
        ValueError: If ``text`` holds no word to search for.
    """
    words = tuple(word for raw in _WORD.findall(text.lower()) if (word := raw.strip(".+'&/-")))
    if text.strip() and not words:
        raise ValueError("query must contain at least one word")
    return MailQuery(words, start, end, max(1, min(limit, MAX_RESULTS)))


def search_mailboxes(db: Session, user_id: int, query: MailQuery) -> SearchOutcome:
    """Searches all of ``user_id``'s active mailboxes at the same time.

    One mailbox that fails or answers too late is reported and does not hold up the others.
    """
    accounts = [_detached(row) for row in EmailService(db).get_accounts(user_id) if row.is_active]
    found: dict[int, tuple[list[MailHit], str | None]] = {}

    def run(account: models.EmailAccount) -> None:
        try:
            search = _search_graph if _is_graph(account) else _search_imap
            found[account.id] = search(account, query)
        except Exception as exc:  # noqa: BLE001 - one broken mailbox must not hide the others' results
            found[account.id] = ([], _reason(exc))
            event_logger.log(
                models.EventType.WARNING,
                "MailSearch",
                f"Could not search {account.email}: {_reason(exc)}",
                user_id=user_id,
            )

    threads = [threading.Thread(target=run, args=(account,), daemon=True, name="mail-search") for account in accounts]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + _SEARCH_DEADLINE_SECONDS
    for thread in threads:
        thread.join(max(0.0, deadline - time.monotonic()))

    hits: list[MailHit] = []
    problems: list[dict[str, str]] = []
    for account in accounts:
        account_hits, problem = found.get(account.id, ([], "the mailbox did not answer in time"))
        hits.extend(account_hits)
        if problem:
            problems.append({"mailbox": str(account.email), "reason": problem})
    hits.sort(key=lambda hit: hit.received_at, reverse=True)
    return SearchOutcome(hits[: query.limit], problems)


def read_message(db: Session, user_id: int, ref: str) -> dict[str, Any]:
    """Reads one message that :func:`search_mailboxes` found, straight from the mailbox.

    Raises:
        ValueError: If ``ref`` is malformed, names no active mailbox of ``user_id``, or the message is gone.
    """
    account_part, _, rest = ref.partition(":")
    kind, _, target = rest.partition(":")
    if not account_part.isdecimal() or not target:
        raise ValueError("ref must be one that search_emails returned")
    row = EmailService(db).get_account_for_user(int(account_part), user_id)
    if row is None or not row.is_active:
        raise ValueError(f"message {ref} not found")
    account = _detached(row)
    if _is_graph(account):
        if kind != _GRAPH_REF:
            raise ValueError("ref must be one that search_emails returned")
        payload = _read_graph(account, target)
    else:
        uid, _, folder = target.partition(":")
        if not kind.isdecimal() or not uid.isdecimal() or not folder:
            raise ValueError("ref must be one that search_emails returned")
        payload = _read_imap(account, folder, int(kind), int(uid))
    return {"ref": ref, "account_id": account.id, "mailbox": account.email, **payload}


def _detached(row: models.EmailAccount) -> models.EmailAccount:
    """A copy without a session, safe to use on another thread."""
    return models.EmailAccount(**{column.key: getattr(row, column.key) for column in row.__table__.columns})


def _is_graph(account: models.EmailAccount) -> bool:
    return account.auth_type == oauth_connection_service.MICROSOFT


def _reason(exc: Exception) -> str:
    return (str(exc).strip() or exc.__class__.__name__)[:200]


# --- Outlook ----------------------------------------------------------------------


def _search_graph(account: models.EmailAccount, query: MailQuery) -> tuple[list[MailHit], str | None]:
    client = graph_mail_service.read_client(account)
    try:
        items = client.search_mailbox(" ".join(query.words), start=query.start, end=query.end, limit=query.limit)
    finally:
        client.close()
    return [
        MailHit(
            ref=f"{account.id}:{_GRAPH_REF}:{item['id']}",
            account_id=account.id,
            mailbox=account.email,
            folder=None,
            message_id=item.get("internetMessageId"),
            sender=((item.get("from") or {}).get("emailAddress") or {}).get("address") or "",
            subject=item.get("subject") or "",
            snippet=(item.get("bodyPreview") or "")[:_SNIPPET_CHARS].strip(),
            received_at=datetime.fromisoformat(item["receivedDateTime"].replace("Z", "+00:00")),
        )
        for item in items
    ], None


def _read_graph(account: models.EmailAccount, message_id: str) -> dict[str, Any]:
    client = graph_mail_service.read_client(account)
    try:
        message = client.get_message(message_id, max_chars=MAX_BODY_CHARS)
    finally:
        client.close()
    return {
        "sender": message["from"]["address"] or "",
        "to": [entry["address"] for entry in message["to"]],
        "cc": [entry["address"] for entry in message["cc"]],
        "subject": message["subject"] or "",
        "received_at": message["received"],
        "body": message["body"],
        "body_truncated": message["body_truncated"],
    }


# --- Gmail and other IMAP servers ---------------------------------------------------


@dataclass(frozen=True)
class _Candidate:
    folder: str
    uid_validity: int
    uid: int
    received_at: datetime
    headers: Message


def _unique(candidates: list[_Candidate]) -> list[_Candidate]:
    """Drops copies of one message that lie in several folders."""
    kept: dict[object, _Candidate] = {}
    for item in candidates:
        kept.setdefault(_message_id(item.headers) or (item.folder, item.uid), item)
    return list(kept.values())


def _message_id(message: Message) -> str | None:
    return str(message.get("Message-ID") or "").strip() or None


def _connect(account: models.EmailAccount) -> IMAPClient:
    client = IMAPClient(account.imap_server, port=account.imap_port, ssl=True, timeout=_SOCKET_TIMEOUT_SECONDS)
    client.normalise_times = False  # keep INTERNALDATE's own offset instead of naive local time
    try:
        imap_service.log_in(client, account)
    except Exception:
        client.shutdown()
        raise
    return client


def _folders(client: IMAPClient, *, gmail: bool) -> list[str]:
    """The folders to search: Gmail's "All Mail" alone, elsewhere every folder but spam, trash and drafts."""
    names: list[str] = []
    for flags, delimiter, name in client.list_folders():
        lowered = {bytes(flag).lower() for flag in flags}
        if gmail and b"\\all" in lowered:
            return [name]
        separator = delimiter.decode() if isinstance(delimiter, bytes) else delimiter
        path = name.lower().split(separator) if separator else [name.lower()]
        if lowered & _SKIPPED_FLAGS or _SKIPPED_NAMES.intersection(path):
            continue
        names.append(name)
    return sorted(names, key=lambda name: name.upper() != "INBOX")


def _find_uids(client: IMAPClient, query: MailQuery, *, gmail: bool) -> list[int]:
    if gmail:
        # Gmail reads bare dates as Pacific time, so the window goes over as epoch seconds.
        terms = list(query.words)
        if query.start is not None:
            terms.append(f"after:{int(query.start.timestamp()) - 1}")
        if query.end is not None:
            terms.append(f"before:{int(query.end.timestamp()) + 1}")
        return list(client.gmail_search(" ".join(terms)))
    criteria: list[str | date] = []
    for word in query.words:
        criteria += ["TEXT", word]
    # IMAP compares whole days and ignores the time zone; the exact window is applied to the hits.
    if query.start is not None:
        criteria += ["SENTSINCE", (query.start - timedelta(days=1)).date()]
    if query.end is not None:
        criteria += ["SENTBEFORE", (query.end + timedelta(days=2)).date()]
    charset = None if all(word.isascii() for word in query.words) else "UTF-8"
    return list(client.search(criteria, charset))


def _candidates(client: IMAPClient, folder: str, query: MailQuery, *, gmail: bool) -> list[_Candidate]:
    uid_validity = int(client.select_folder(folder, readonly=True)[b"UIDVALIDITY"])
    uids = sorted(_find_uids(client, query, gmail=gmail), reverse=True)
    found: list[_Candidate] = []
    # Newest first, on past hits the wider day window let in, until enough of them really lie in the window.
    for offset in range(0, min(len(uids), _CANDIDATES_PER_FOLDER * _MAX_BATCHES), _CANDIDATES_PER_FOLDER):
        batch = uids[offset : offset + _CANDIDATES_PER_FOLDER]
        for uid, data in client.fetch(batch, [_HEADERS, b"INTERNALDATE", b"FLAGS"]).items():
            if b"\\Draft" in data.get(b"FLAGS", ()):
                continue
            raw = next((value for key, value in data.items() if key.startswith(b"BODY[")), b"") or b""
            headers = email.message_from_bytes(raw)
            received_at = _received_at(headers, data.get(b"INTERNALDATE"))
            if query.covers(received_at):
                found.append(_Candidate(folder, uid_validity, uid, received_at, headers))
        if len(found) >= query.limit:
            break
    return found


def _search_imap(account: models.EmailAccount, query: MailQuery) -> tuple[list[MailHit], str | None]:
    with _connect(account) as client:
        gmail = client.has_capability("X-GM-EXT-1")
        folders = _folders(client, gmail=gmail)
        started = time.monotonic()
        candidates: list[_Candidate] = []
        left_out: list[str] = []
        error: Exception | None = None
        for folder in folders:
            if time.monotonic() - started > _FOLDER_BUDGET_SECONDS:
                left_out.append(folder)
                continue
            try:
                candidates += _candidates(client, folder, query, gmail=gmail)
            except IMAPClient.AbortError:
                raise  # the connection is gone
            except IMAPClient.Error as exc:
                logger.info("Could not search a folder of account %s: %s", account.id, exc)
                left_out.append(folder)
                error = exc
        if error is not None and len(left_out) == len(folders):
            raise error
        candidates.sort(key=lambda item: item.received_at, reverse=True)
        chosen = _unique(candidates)[: query.limit]
        snippets = _snippets(client, chosen)
    hits = [
        MailHit(
            ref=f"{account.id}:{item.uid_validity}:{item.uid}:{item.folder}",
            account_id=account.id,
            mailbox=account.email,
            folder=item.folder,
            message_id=_message_id(item.headers),
            sender=email_utils.parseaddr(_header(item.headers, "From"))[1],
            subject=_header(item.headers, "Subject"),
            snippet=snippets.get((item.folder, item.uid), ""),
            received_at=item.received_at,
        )
        for item in chosen
    ]
    problem = f"{len(left_out)} of {len(folders)} folders not searched: {', '.join(left_out)}" if left_out else None
    return hits, problem[:300] if problem else None


def _snippets(client: IMAPClient, chosen: list[_Candidate]) -> dict[tuple[str, int], str]:
    """The first words of each message, from its first kilobytes only (attachments stay on the server)."""
    snippets: dict[tuple[str, int], str] = {}
    for folder in dict.fromkeys(item.folder for item in chosen):
        client.select_folder(folder, readonly=True)
        uids = [item.uid for item in chosen if item.folder == folder]
        for uid, data in client.fetch(uids, [f"BODY.PEEK[]<0.{_SNIPPET_BYTES}>".encode()]).items():
            raw = data.get(b"BODY[]<0>") or b""
            text = " ".join(_text(email.message_from_bytes(raw)).split())
            snippets[(folder, uid)] = text[:_SNIPPET_CHARS]
    return snippets


def _read_imap(account: models.EmailAccount, folder: str, uid_validity: int, uid: int) -> dict[str, Any]:
    with _connect(account) as client:
        selected = client.select_folder(folder, readonly=True)
        part = f"BODY.PEEK[]<0.{_MESSAGE_BYTES}>".encode()
        # After a UIDVALIDITY change the UID names another message.
        same = int(selected[b"UIDVALIDITY"]) == uid_validity
        data = client.fetch([uid], [part, b"INTERNALDATE"]).get(uid) if same else None
    raw = (data or {}).get(b"BODY[]<0>")
    if not data or not raw:
        raise ValueError("the message is no longer there; search again")
    message = email.message_from_bytes(raw)
    body = _text(message)
    return {
        "folder": folder,
        "sender": email_utils.parseaddr(_header(message, "From"))[1],
        "to": _addresses(message, "To"),
        "cc": _addresses(message, "Cc"),
        "subject": _header(message, "Subject"),
        "received_at": _received_at(message, data.get(b"INTERNALDATE")).isoformat(),
        "body": body[:MAX_BODY_CHARS],
        "body_truncated": len(body) > MAX_BODY_CHARS or len(raw) >= _MESSAGE_BYTES,
    }


def _header(message: Message, name: str) -> str:
    """A header as readable text (``=?utf-8?…?=`` decoded), unfolded onto one line."""
    raw = str(message.get(name) or "")
    # A broken encoding or unknown charset leaves the raw header, which is still better than nothing.
    with contextlib.suppress(ValueError, LookupError):
        raw = str(make_header(decode_header(raw)))
    return " ".join(raw.split())


def _addresses(message: Message, name: str) -> list[str]:
    return [address for _, address in email_utils.getaddresses([_header(message, name)]) if address]


def _received_at(message: Message, internal_date: datetime | None) -> datetime:
    """The Date header, like the mail sync, else the server's own date."""
    try:
        moment = email_utils.parsedate_to_datetime(str(message.get("Date") or ""))
    except (ValueError, TypeError):
        moment = internal_date or datetime.fromtimestamp(0, UTC)
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def _text(message: Message) -> str:
    """The plain-text body, or the text of the HTML body when there is no plain one."""
    plain: list[str] = []
    html: list[str] = []
    for part in message.walk():
        target = {"text/plain": plain, "text/html": html}.get(part.get_content_type())
        if target is None or part.get_content_disposition() == "attachment":
            continue
        payload = part.get_payload(decode=True)
        if not isinstance(payload, bytes):
            continue
        try:
            text = payload.decode(part.get_content_charset() or "utf-8", errors="ignore")
        except LookupError:
            text = payload.decode("utf-8", errors="ignore")
        if text.strip():
            target.append(text.strip())
    return "\n\n".join(plain) if plain else html_to_text("\n\n".join(html))
