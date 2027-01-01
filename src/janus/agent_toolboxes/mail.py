"""Mail-focused Janus agent tools."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from langchain_core.tools import BaseTool, tool

from janus import models, time_utils
from janus.agent_toolboxes.mail_waiting import build_waiting_mail_tool
from janus.agent_toolboxes.shared import ToolContext, iso, parse_priority
from janus.services import mail_search, stored_mail_search, tool_undo, tool_undo_inverses
from janus.services.email_sender import EmailSender
from janus.services.email_service import EmailService

_BODY_SEARCH_RECENT_CANDIDATE_LIMIT = 250


def _serialize_email_summary(row: models.EmailRecord) -> dict[str, Any]:
    """Return a summary payload for an email record."""
    return {
        "id": row.id,
        "sender": row.sender,
        "subject": row.subject,
        "snippet": row.snippet,
        "priority": row.priority.value,
        "received_at": iso(row.received_at),
    }


def _serialize_email_detail(row: models.EmailRecord) -> dict[str, Any]:
    """Return a detailed payload for an email record."""
    payload = _serialize_email_summary(row)
    payload.update(
        {
            "body": row.body,
            "reasoning": row.reasoning,
            "classification_confidence": row.classification_confidence.value if row.classification_confidence else None,
            "account_id": row.account_id,
            "is_read": row.is_read,
        }
    )
    return payload


def _build_list_accounts_tool(context: ToolContext) -> BaseTool:
    """Build the tool that names the mailboxes a new email can be sent from."""

    @tool("list_mail_accounts")
    def list_mail_accounts() -> list[dict[str, Any]]:
        """Lists the user's active mailboxes: the ids send_email takes as account_id."""
        rows = EmailSender(context.db).list_sender_accounts(context.user.id)
        return [{"account_id": row.id, "name": row.name, "address": row.email} for row in rows]

    return list_mail_accounts


def _normalize_recipients(values: list[str] | None) -> list[str]:
    """Normalize and validate a recipient list."""
    cleaned = [value.strip() for value in values or [] if value and value.strip()]
    if len(cleaned) != len(set(cleaned)):
        # Preserve caller order while removing duplicates.
        cleaned = list(dict.fromkeys(cleaned))
    return cleaned


def _normalize_email_ids(email_ids: list[int]) -> list[int]:
    """Validate and de-duplicate email ids while preserving order."""
    if not email_ids:
        raise ValueError("email_ids must not be empty")
    normalized: list[int] = []
    seen: set[int] = set()
    for email_id in email_ids:
        if email_id <= 0:
            raise ValueError("email_ids must contain positive integers")
        if email_id not in seen:
            normalized.append(email_id)
            seen.add(email_id)
    return normalized


def _parse_email_datetime(value: str, *, field_name: str) -> datetime:
    """Parse an ISO-8601 datetime string into a normalized UTC timestamp."""
    try:
        parsed = time_utils.normalize_timestamp(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid ISO-8601 datetime") from exc
    if parsed is None:
        raise ValueError(f"{field_name} must be a valid ISO-8601 datetime")
    return parsed.astimezone(UTC)


def _resolve_email_time_bounds(
    *,
    since_hours: int | None,
    start_at: str | None,
    end_at: str | None,
    date_preset: str | None,
) -> tuple[datetime | None, datetime | None]:
    """Resolve supported email time filters into concrete UTC bounds.

    ``today`` and ``yesterday`` use UTC day boundaries because Janus does not
    currently persist a per-user timezone for mail-tool filtering.
    """
    if since_hours is not None and since_hours < 0:
        raise ValueError("since_hours must be greater than or equal to 0")
    if date_preset and (start_at is not None or end_at is not None):
        raise ValueError("date_preset cannot be combined with start_at or end_at")

    now = time_utils.utcnow()
    resolved_start: datetime | None = None
    resolved_end: datetime | None = None

    if date_preset:
        cleaned_preset = date_preset.strip().lower()
        start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if cleaned_preset == "today":
            resolved_start = start_of_today
            resolved_end = start_of_today + timedelta(days=1)
        elif cleaned_preset == "yesterday":
            resolved_start = start_of_today - timedelta(days=1)
            resolved_end = start_of_today
        elif cleaned_preset == "last_24_hours":
            resolved_start = now - timedelta(hours=24)
            resolved_end = now
        else:
            raise ValueError("date_preset must be one of: today, yesterday, last_24_hours")

    if since_hours is not None:
        since_start = now - timedelta(hours=since_hours)
        resolved_start = since_start if resolved_start is None else max(resolved_start, since_start)

    if start_at is not None:
        resolved_start = _parse_email_datetime(start_at, field_name="start_at")
    if end_at is not None:
        resolved_end = _parse_email_datetime(end_at, field_name="end_at")
    if resolved_start is not None and resolved_end is not None and resolved_start >= resolved_end:
        raise ValueError("start_at must be earlier than end_at")

    return (resolved_start, resolved_end)


def _in_a_chat(context: ToolContext) -> bool:
    """Whether the user is there and asked for this: only a live chat turn collects UI blocks."""
    return context.ui_blocks is not None


def _before(context: ToolContext, service: EmailService, email_ids: list[int]) -> dict[str, Any] | None:
    """The labels and rules before a relabel, where the call can be undone."""
    return tool_undo_inverses.mail_before(service.db, context.user, email_ids) if tool_undo.wanted() else None


def _offer_undo(context: ToolContext, service: EmailService, tool_name: str, before: dict[str, Any] | None) -> None:
    """Offer to take a relabel back: the old labels, and the rule the correction taught."""
    filed = tool_undo_inverses.mail_filed(service.db, context.user, before) if before else None
    if filed is not None:
        tool_undo.offer(
            context.db.get_bind(),
            context.user.id,
            tool_name,
            tool_undo.MAIL_FILED,
            filed,
            conversation_id=context.conversation_id,
        )


def _search_stored(
    context: ToolContext, query: str, start: datetime | None, end: datetime | None, limit: int
) -> list[models.EmailRecord]:
    """Search the stored mail of the user (``services/stored_mail_search.py``)."""
    return stored_mail_search.search(
        context.db, context.user.id, query, start, end, limit, body_candidates=_BODY_SEARCH_RECENT_CANDIDATE_LIMIT
    )


def _add_mailbox_hits(
    context: ToolContext, stored: list[models.EmailRecord], query: mail_search.MailQuery, limit: int
) -> dict[str, Any]:
    """Search the mailboxes themselves and merge their hits with the ``stored`` ones, newest first.

    A hit Janus has stored is answered with the stored email, so that it keeps its id and priority.
    """
    outcome = mail_search.search_mailboxes(context.db, context.user.id, query)
    service = EmailService(context.db)
    known = {
        (row.account_id, row.message_id): row
        for row in service.query_emails_for_user(context.user.id).filter(
            models.EmailRecord.message_id.in_([hit.message_id for hit in outcome.hits if hit.message_id])
        )
    }
    rows = {row.id: row for row in stored}
    entries: list[tuple[datetime, dict[str, Any]]] = []
    for hit in outcome.hits:
        row = known.get((hit.account_id, hit.message_id))
        if row is not None:
            rows[row.id] = row
            continue
        entries.append(
            (
                hit.received_at,
                {
                    "ref": hit.ref,
                    "mailbox": hit.mailbox,
                    "folder": hit.folder,
                    "sender": hit.sender,
                    "subject": hit.subject,
                    "snippet": hit.snippet,
                    "received_at": iso(hit.received_at),
                },
            )
        )
    oldest = datetime.min.replace(tzinfo=UTC)
    for row in rows.values():
        entries.append((time_utils.normalize_timestamp(row.received_at) or oldest, _serialize_email_summary(row)))
    entries.sort(key=lambda entry: entry[0], reverse=True)
    return {"emails": [payload for _, payload in entries[:limit]], "not_searched": outcome.problems}


def _build_read_mailbox_tool(context: ToolContext) -> BaseTool:
    """Build the tool that opens a search hit Janus has not stored."""

    @tool("read_mailbox_email")
    def read_mailbox_email(ref: str) -> dict[str, Any]:
        """Reads an email that search_emails returned with a ref instead of an id, from the mailbox itself."""
        return mail_search.read_message(context.db, context.user.id, ref)

    return read_mailbox_email


def _build_draft_tool(context: ToolContext) -> BaseTool:
    """Build ``save_email_draft`` for the current user."""
    db = context.db

    @tool("save_email_draft")
    def save_email_draft(
        to: list[str],
        subject: str,
        body: str,
        account_id: int | None = None,
        cc: list[str] | None = None,
        reply_to_email_id: int | None = None,
    ) -> dict[str, Any]:
        """Puts a plain-text email into the Drafts folder of one of the user's mailboxes; nothing is sent.

        Use it when the user wants to finish or send a mail themselves in their mail program. To draft an answer
        to a stored email, pass its id as reply_to_email_id: the draft then belongs to that conversation and lies
        in the mailbox the email arrived on. Works for IMAP and Gmail mailboxes, not for Outlook ones.
        """
        normalized_to = _normalize_recipients(to)
        if not normalized_to:
            raise ValueError("at least one recipient is required")
        if not subject.strip():
            raise ValueError("subject must not be blank")
        if not body.strip():
            raise ValueError("body must not be blank")
        return EmailSender(db).save_draft(
            user_id=context.user.id,
            account_id=account_id,
            to=normalized_to,
            subject=subject.strip(),
            body=body,
            cc=_normalize_recipients(cc),
            reply_to_email_id=reply_to_email_id,
        )

    return save_email_draft


def build_mail_tools(context: ToolContext, *, search_mailboxes: bool = True) -> list[BaseTool]:  # noqa: C901
    """Build tools for reading, relabeling, batching, and sending mail.

    Without ``search_mailboxes`` the read tools see only the mail Janus has stored.
    """
    db = context.db
    service = EmailService(db)

    @tool("search_emails")
    def search_emails(
        query: str = "",
        limit: int = 10,
        since_hours: int | None = None,
        start_at: str | None = None,
        end_at: str | None = None,
        date_preset: str | None = None,
    ) -> dict[str, Any]:
        """Search all the user's mail by text and/or a UTC time window, newest first.

        Looks at the mail Janus stored and in every connected mailbox itself (Gmail, Outlook, IMAP), old mail
        and all folders included, except spam, trash and drafts. Use a few plain words that must all occur;
        search operators such as from: do not work. An email with an "id" opens with get_email_detail, one
        with a "ref" with read_mailbox_email. "not_searched" names mailboxes that could not be searched:
        tell the user, because mail may be missing.
        """
        if limit <= 0:
            return {"emails": [], "not_searched": []}
        cleaned_query = query.strip()
        start_bound, end_bound = _resolve_email_time_bounds(
            since_hours=since_hours,
            start_at=start_at,
            end_at=end_at,
            date_preset=date_preset,
        )
        if not cleaned_query and start_bound is None:
            raise ValueError("provide query or a bounded lower time filter")
        rows = _search_stored(context, cleaned_query, start_bound, end_bound, limit)
        if not search_mailboxes:
            return {"emails": [_serialize_email_summary(row) for row in rows], "not_searched": []}
        return _add_mailbox_hits(
            context, rows, mail_search.build_query(cleaned_query, start_bound, end_bound, limit), limit
        )

    @tool("get_email_detail")
    def get_email_detail(email_id: int) -> dict[str, Any]:
        """Returns detail for a single stored email."""
        row = service.get_email_for_user(email_id, context.user.id)
        if row is None:
            raise ValueError(f"email {email_id} not found")
        return _serialize_email_detail(row)

    @tool("get_email_details_batch")
    def get_email_details_batch(email_ids: list[int]) -> dict[str, Any]:
        """Returns detailed payloads for multiple emails by id."""
        normalized_ids = _normalize_email_ids(email_ids)
        rows = service.get_emails_for_user(normalized_ids, context.user.id)
        rows_by_id = {row.id: row for row in rows}
        found_ids = [email_id for email_id in normalized_ids if email_id in rows_by_id]
        return {
            "emails": [_serialize_email_detail(rows_by_id[email_id]) for email_id in found_ids],
            "missing_ids": [email_id for email_id in normalized_ids if email_id not in rows_by_id],
        }

    @tool("relabel_email")
    def relabel_email(email_id: int, priority: str) -> dict[str, Any]:
        """Updates EmailRecord.priority (IMPORTANT/DIGEST/IGNORE/SPAM)."""
        before = _before(context, service, [email_id])
        row = service.update_email_priority_for_user(
            email_id, parse_priority(priority), context.user, by_user=_in_a_chat(context)
        )
        if row is None:
            raise ValueError(f"email {email_id} not found")
        _offer_undo(context, service, "relabel_email", before)
        return {
            "id": row.id,
            "priority": row.priority.value,
        }

    @tool("relabel_emails_batch")
    def relabel_emails_batch(email_ids: list[int], priority: str) -> dict[str, Any]:
        """Updates the priority for multiple emails and reports any missing ids."""
        normalized_ids = _normalize_email_ids(email_ids)
        parsed_priority = parse_priority(priority)
        updated: list[dict[str, Any]] = []
        missing_ids: list[int] = []
        before = _before(context, service, normalized_ids)
        for email_id in normalized_ids:
            row = service.update_email_priority_for_user(
                email_id, parsed_priority, context.user, by_user=_in_a_chat(context)
            )
            if row is None:
                missing_ids.append(email_id)
                continue
            updated.append({"id": row.id, "priority": row.priority.value})
        _offer_undo(context, service, "relabel_emails_batch", before)
        return {
            "priority": parsed_priority.value,
            "updated": updated,
            "missing_ids": missing_ids,
        }

    @tool("send_email")
    def send_email(
        to: list[str],
        subject: str,
        body: str,
        account_id: int | None = None,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        reply_to_email_id: int | None = None,
    ) -> dict[str, Any]:
        """Sends a plain-text email from one of the user's mailboxes (IMAP, Gmail or Outlook).

        To answer a stored email, pass its id as reply_to_email_id: the reply then stays in that
        conversation and goes out from the mailbox it arrived on. Still name the recipients in
        ``to``, and keep the original subject with "Re: " in front. For a new email from a user
        with several mailboxes, take account_id from list_mail_accounts first.
        """
        normalized_to = _normalize_recipients(to)
        normalized_cc = _normalize_recipients(cc)
        normalized_bcc = _normalize_recipients(bcc)
        if not normalized_to:
            raise ValueError("at least one recipient is required")
        if not subject.strip():
            raise ValueError("subject must not be blank")
        if not body.strip():
            raise ValueError("body must not be blank")
        return EmailSender(db).send(
            user_id=context.user.id,
            account_id=account_id,
            to=normalized_to,
            subject=subject.strip(),
            body=body,
            cc=normalized_cc,
            bcc=normalized_bcc,
            reply_to_email_id=reply_to_email_id,
        )

    return [
        search_emails,
        *([_build_read_mailbox_tool(context)] if search_mailboxes else []),
        get_email_detail,
        get_email_details_batch,
        _build_list_accounts_tool(context),
        build_waiting_mail_tool(context),
        relabel_email,
        relabel_emails_batch,
        send_email,
        _build_draft_tool(context),
    ]
