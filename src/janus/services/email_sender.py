"""Outgoing mail: which mailbox sends, how it signs in, and how a reply stays in its thread."""

import imaplib
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid
from typing import Any

from sqlalchemy.orm import Session

from janus import event_logger, models, security
from janus.connectors.microsoft_graph import GraphError
from janus.mail import imap_drafts
from janus.mail import sent as mail_sent
from janus.services import mailbox_oauth_service, oauth_connection_service
from janus.services.base import BaseService
from janus.services.email_service import EmailService
from janus.time_utils import utcnow

_GMAIL_SMTP_HOST = "smtp.gmail.com"
#: One Message-ID token; long ones must stay on one line, because folding would encode them and break threading.
_MESSAGE_ID = re.compile(r"<[!-;=?-~]{1,900}>")
_OUTGOING_POLICY = SMTP.clone(max_line_length=998)
_KNOWN_SMTP_HOSTS_BY_IMAP_HOST = {
    "imap.gmail.com": "smtp.gmail.com",
    "imap.mail.yahoo.com": "smtp.mail.yahoo.com",
    "imap.mail.me.com": "smtp.mail.me.com",
    "imap.fastmail.com": "smtp.fastmail.com",
    "imap.zoho.com": "smtp.zoho.com",
    "imap.mail.att.net": "smtp.mail.att.net",
    "imap-mail.outlook.com": "smtp-mail.outlook.com",
    "outlook.office365.com": "smtp.office365.com",
}
_KNOWN_SMTP_HOSTS_BY_EMAIL_DOMAIN = {
    "gmail.com": "smtp.gmail.com",
    "googlemail.com": "smtp.gmail.com",
    "yahoo.com": "smtp.mail.yahoo.com",
    "icloud.com": "smtp.mail.me.com",
    "mac.com": "smtp.mail.me.com",
    "me.com": "smtp.mail.me.com",
    "outlook.com": "smtp-mail.outlook.com",
    "hotmail.com": "smtp-mail.outlook.com",
    "live.com": "smtp-mail.outlook.com",
    "msn.com": "smtp-mail.outlook.com",
}


class EmailSender(BaseService):
    """Sends plain-text mail from a user's own mailboxes."""

    _EMAIL_SEND_FAILURE_MESSAGE = "unable to send email with the configured SMTP settings"

    def __init__(self, db: Session):
        """Ownership checks go through ``EmailService``."""
        super().__init__(db)
        self._emails = EmailService(db)

    def _resolve_outgoing_account_for_user(self, account_id: int | None, user_id: int) -> models.EmailAccount:
        """Resolve which of ``user_id``'s own active accounts sends outgoing mail (JAN-286).

        Another user's account answers exactly like a missing one, and the
        implicit choice only ever considers ``user_id``'s accounts.
        """
        if account_id is not None:
            account = self._emails.get_account_for_user(account_id, user_id)
            if account is None:
                raise ValueError(f"email account {account_id} not found")
            if not account.is_active:
                raise ValueError(f"email account {account_id} is inactive")
            return account

        active_accounts = self.list_sender_accounts(user_id)
        if not active_accounts:
            raise ValueError("no active email accounts are configured")
        if len(active_accounts) > 1:
            choices = ", ".join(f"{account.id} ({account.email})" for account in active_accounts)
            raise ValueError(f"multiple active email accounts exist; provide account_id explicitly: {choices}")
        return active_accounts[0]

    def _resolve_smtp_host(self, account: models.EmailAccount) -> str:
        """Resolve the SMTP host to use for an outgoing email from the account's own settings."""
        imap_host = (account.imap_server or "").strip()
        if not imap_host:
            raise ValueError("selected email account is missing an IMAP server")

        normalized_imap_host = imap_host.lower().rstrip(".")
        mapped_host = _KNOWN_SMTP_HOSTS_BY_IMAP_HOST.get(normalized_imap_host)
        if mapped_host is not None:
            return mapped_host

        account_domain = None
        for candidate in ((account.email or "").strip(), (account.username or "").strip()):
            if "@" not in candidate:
                continue
            account_domain = candidate.rsplit("@", 1)[1].lower()
            mapped_host = _KNOWN_SMTP_HOSTS_BY_EMAIL_DOMAIN.get(account_domain)
            if mapped_host is not None:
                return mapped_host

        if normalized_imap_host.startswith("imap.") and len(normalized_imap_host) > len("imap."):
            return f"smtp.{normalized_imap_host[5:]}"

        return imap_host

    @staticmethod
    def _thread_reference(message_id: str | None) -> str | None:
        """The stored Message-ID as a header value, or ``None`` when it is missing or malformed.

        It comes from the sender, so anything but one plain ``<id>`` token is left out.
        """
        candidate = (message_id or "").strip()
        return candidate if _MESSAGE_ID.fullmatch(candidate) else None

    @classmethod
    def _thread_root(cls, original: models.EmailRecord | None, in_reply_to: str | None) -> str | None:
        """The first mail of the conversation ``original`` belongs to, when that is another mail than itself."""
        key = (original.conversation_key or "") if original is not None and in_reply_to else ""
        root = cls._thread_reference(f"<{key}>") if key and not key.startswith("graph:") else None
        return root if root and root.lower() != (in_reply_to or "").lower() else None

    def _remember_sent(
        self,
        account: models.EmailAccount,
        message: EmailMessage,
        *,
        to: list[str],
        subject: str,
        body: str,
        conversation: str | None = None,
    ) -> None:
        """Keep a mail Janus sent, so its conversation counts as answered and a question in it as waiting."""
        mail_sent.record(
            self.db,
            account,
            mail_sent.SentItem(
                message_id=str(message["Message-ID"]),
                sent_at=utcnow(),
                subject=subject,
                body=body,
                recipients=tuple(to),
                headers={name: str(message[name]) for name in ("In-Reply-To", "References") if message[name]},
                conversation=conversation,
            ),
        )

    @staticmethod
    def _build_message(
        *,
        sender: str,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body: str,
        in_reply_to: str | None,
        thread_root: str | None = None,
    ) -> EmailMessage:
        """Build the plain-text message; ``Bcc`` is stripped by the server or ``smtplib`` on the way out."""
        message = EmailMessage(policy=_OUTGOING_POLICY)
        message["From"] = sender
        message["To"] = ", ".join(to)
        if cc:
            message["Cc"] = ", ".join(cc)
        if bcc:
            message["Bcc"] = ", ".join(bcc)
        message["Subject"] = subject
        if in_reply_to:
            message["In-Reply-To"] = in_reply_to
            # The first mail of the conversation leads, so that every later answer names the same conversation.
            message["References"] = f"{thread_root} {in_reply_to}" if thread_root else in_reply_to
        message.set_content(body)
        return message

    def _send_over_smtp(
        self, account: models.EmailAccount, message: EmailMessage, recipients: list[str]
    ) -> dict[str, Any]:
        """Send over the account's own server (verified STARTTLS), signed in by password or Google token."""
        username = (account.username or account.email or "").strip()
        if not username:
            raise ValueError("selected email account is missing a username")
        token = password = ""
        if account.auth_type == oauth_connection_service.GOOGLE:
            token = mailbox_oauth_service.google_mail_token(self.db, account)
            host = _GMAIL_SMTP_HOST  # never derived from the account: the token goes there
        else:
            password = security.security_service.decrypt(account.password)
            host = self._resolve_smtp_host(account)
        port = 587
        try:
            with smtplib.SMTP(host, port, timeout=30) as smtp:
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
                if token:
                    # A challenge means Google refused the token; the empty answer fetches the real error.
                    smtp.auth(
                        "XOAUTH2",
                        lambda challenge=None: (
                            f"user={username}\x01auth=Bearer {token}\x01\x01" if challenge is None else ""
                        ),
                    )
                else:
                    smtp.login(username, password)
                smtp.send_message(message, from_addr=account.email.strip(), to_addrs=recipients)
        except (smtplib.SMTPException, OSError) as exc:
            self._log_send_failure(account, exc, {"smtp_server": host, "smtp_port": port})
            raise ValueError(self._EMAIL_SEND_FAILURE_MESSAGE) from exc
        return {"smtp_server": host, "smtp_port": port}

    def _send_over_graph(
        self,
        account: models.EmailAccount,
        message: EmailMessage,
        *,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body: str,
    ) -> dict[str, Any]:
        """Send from an Outlook mailbox over Microsoft Graph, which also files it under Sent Items."""
        client = mailbox_oauth_service.microsoft_send_client(self.db, account)
        try:
            if message["In-Reply-To"]:
                client.send_mime(message.as_bytes())
            else:
                client.send_mail(to=to, subject=subject, body=body, cc=cc, bcc=bcc)
        except GraphError as exc:
            self._log_send_failure(account, exc, {"status_code": exc.status_code})
            if not exc.status_code:  # no answer: the request may still have arrived
                raise ValueError("Microsoft did not answer. Check Sent Items before sending this email again.") from exc
            raise ValueError(f"Microsoft did not send the email: {exc}") from exc
        finally:
            client.close()
        return {}

    @staticmethod
    def _log_send_failure(account: models.EmailAccount, exc: Exception, details: dict[str, Any]) -> None:
        event_logger.log(
            models.EventType.WARNING,
            "EmailService",
            "Failed to send outgoing email.",
            {"account_id": account.id, **details, "error_type": type(exc).__name__, "error": str(exc)},
            user_id=account.user_id,
        )

    def list_sender_accounts(self, user_id: int) -> list[models.EmailAccount]:
        """``user_id``'s active mailboxes, the ones mail can be sent from."""
        return (
            self.db.query(models.EmailAccount)
            .filter(models.EmailAccount.user_id == user_id, models.EmailAccount.is_active.is_(True))
            .order_by(models.EmailAccount.id.asc())
            .all()
        )

    def _compose(
        self,
        *,
        user_id: int,
        to: list[str],
        subject: str,
        body: str,
        account_id: int | None,
        cc: list[str] | None,
        bcc: list[str] | None,
        reply_to_email_id: int | None,
    ) -> tuple[models.EmailAccount, str, EmailMessage, models.EmailRecord | None]:
        """The mailbox, its address, the message and the mail it answers, for a mail to send or to keep as a draft."""
        if not to:
            raise ValueError("at least one recipient is required")
        cc, bcc = cc or [], bcc or []

        in_reply_to = original = None
        if reply_to_email_id is not None:
            original = self._emails.get_email_for_user(reply_to_email_id, user_id)
            if original is None:
                raise ValueError(f"email {reply_to_email_id} not found")
            in_reply_to = self._thread_reference(original.message_id)
            account_id = original.account_id if account_id is None else account_id

        account = self._resolve_outgoing_account_for_user(account_id, user_id)
        sender = (account.email or "").strip()
        if not sender:
            raise ValueError("selected email account is missing a sender email address")

        message = self._build_message(
            sender=sender,
            to=to,
            cc=cc,
            bcc=bcc,
            subject=subject,
            body=body,
            in_reply_to=in_reply_to,
            thread_root=self._thread_root(original, in_reply_to),
        )
        return account, sender, message, original

    def save_draft(
        self,
        *,
        user_id: int,
        to: list[str],
        subject: str,
        body: str,
        account_id: int | None = None,
        cc: list[str] | None = None,
        reply_to_email_id: int | None = None,
    ) -> dict[str, Any]:
        """Put a plain-text mail into the Drafts folder of one of ``user_id``'s own mailboxes; nothing is sent.

        The mailbox is chosen as for :meth:`send`. Outlook mailboxes cannot take drafts: Janus may read and send
        their mail, not change the mailbox.
        """
        account, sender, message, _original = self._compose(
            user_id=user_id, to=to, subject=subject, body=body, account_id=account_id, cc=cc, bcc=None,
            reply_to_email_id=reply_to_email_id,
        )  # fmt: skip
        if account.auth_type == oauth_connection_service.MICROSOFT:
            raise ValueError(
                "Janus cannot put drafts into an Outlook mailbox: it has no permission to change that mailbox."
            )
        message["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2] or None)
        message["Date"] = formatdate(localtime=False)
        try:
            folder = imap_drafts.append(account, message.as_bytes())
        except (imaplib.IMAP4.error, OSError, oauth_connection_service.ConnectionUnusableError) as exc:
            self._log_send_failure(account, exc, {"action": "save_draft"})
            raise ValueError(f"The draft could not be saved in {sender}: {exc}") from exc
        return {
            "status": "draft_saved",
            "account_id": account.id,
            "from": sender,
            "folder": folder,
            "to": to,
            "subject": subject,
            "in_thread": message["In-Reply-To"] is not None,
        }

    def send(
        self,
        *,
        user_id: int,
        to: list[str],
        subject: str,
        body: str,
        account_id: int | None = None,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        reply_to_email_id: int | None = None,
    ) -> dict[str, Any]:
        """Send a plain-text email from one of ``user_id``'s own active accounts.

        The route comes from the account, never from a caller: its own SMTP server for a password
        mailbox, Gmail's SMTP server for a Google one, Microsoft Graph for an Outlook one.
        ``reply_to_email_id`` keeps the mail in that message's thread and, without an
        ``account_id``, sends from the mailbox it arrived on. It never adds a recipient.
        """
        account, sender, message, original = self._compose(
            user_id=user_id, to=to, subject=subject, body=body, account_id=account_id, cc=cc, bcc=bcc,
            reply_to_email_id=reply_to_email_id,
        )  # fmt: skip
        cc, bcc = cc or [], bcc or []
        in_reply_to = message["In-Reply-To"]
        try:
            if account.auth_type == oauth_connection_service.MICROSOFT:
                route = self._send_over_graph(account, message, to=to, cc=cc, bcc=bcc, subject=subject, body=body)
            else:
                # Named here so the mail is known as sent at once; an Outlook mail is read from Sent Items.
                message["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2] or None)
                route = self._send_over_smtp(account, message, [*to, *cc, *bcc])
                self._remember_sent(
                    account,
                    message,
                    to=[*to, *cc],
                    subject=subject,
                    body=body,
                    conversation=original.conversation_key if original is not None else None,
                )
        except oauth_connection_service.ConnectionUnusableError as exc:
            self._log_send_failure(account, exc, {})
            raise ValueError(str(exc)) from exc
        if original is not None and original.needs_reply:
            original.needs_reply = False
            self.db.commit()

        return {
            "status": "sent",
            "account_id": account.id,
            "from": sender,
            "to": to,
            "cc": cc,
            "bcc_count": len(bcc),
            "subject": subject,
            "in_thread": in_reply_to is not None,
            **route,
        }
