"""Who Janus may message without a person approving that exact message.

The prompt-injection rules (:mod:`janus.prompt_injection`) catch text written to
steer a model; they cannot catch a plain request ("could you let Mark know what
Thomas did?") or a planted address. What they would steer towards is a message
to someone. So every tool that messages a person checks its recipients against
what the *user* wrote: an address, number or chat named in the user's own chat
messages, in the user's own trigger definition, or one of the user's own mail
addresses. A recipient that only appears in outside content (mail, chats, web
pages, memory, a follow-up Janus scheduled itself) is refused, unless the user
approved this very call on an approval card, where they saw the recipient.

The refusal tells the model to ask the user to confirm the recipient; once the
user names it in a message, it is trusted for that conversation.

See "Recipient check" in ``docs/docs/tech-spec/llm-agent-safety.md``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from email.utils import getaddresses

from sqlalchemy.orm import Session

from janus import database, models

#: Tools that message a person, and the arguments that name the recipients.
RECIPIENT_ARGUMENTS: dict[str, tuple[str, ...]] = {
    "send_email": ("to", "cc", "bcc"),
    "microsoft_send_mail": ("to", "cc"),
    "send_whatsapp_message": ("phone_number", "conversation_id"),
    "microsoft_send_teams_message": ("chat_id",),
}
RECIPIENT_TOOL_NAMES: frozenset[str] = frozenset(RECIPIENT_ARGUMENTS)

#: Call-log detail of a call refused for a recipient the user never named.
UNTRUSTED_RECIPIENT_REASON = "untrusted_recipient"

#: Phone numbers match on their last digits, so +49 151… and 0151… are the same number.
_PHONE_MATCH_DIGITS = 9
_MIN_PHONE_DIGITS = 7
_PHONE_TOKEN = re.compile(r"\+?\d[\d ()./-]{5,22}\d")
_EMAIL_TOKEN = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
#: "@example.com" written on its own (not inside an address) trusts that whole domain.
_DOMAIN_TOKEN = re.compile(r"(?<![\w.+'-])@([\w-]+(?:\.[\w-]+)+)")
_NON_DIGITS = re.compile(r"\D")


def _digits(value: str) -> str:
    return _NON_DIGITS.sub("", value)


def _same_number(left: str, right: str) -> bool:
    if min(len(left), len(right)) < _MIN_PHONE_DIGITS:
        return False
    tail = min(_PHONE_MATCH_DIGITS, len(left), len(right))
    return left[-tail:] == right[-tail:]


@dataclass
class OutboundTrust:
    """The recipients one step may message without a per-call approval."""

    trusted_text: str = ""
    emails: set[str] = field(default_factory=set)
    domains: set[str] = field(default_factory=set)
    numbers: list[str] = field(default_factory=list)

    @classmethod
    def build(cls, db: Session, user: models.User, trusted_text: str) -> OutboundTrust:
        """Collect what the user wrote, plus the user's own mail addresses."""
        trust = cls(trusted_text=trusted_text.casefold())
        trust.emails = {match.casefold() for match in _EMAIL_TOKEN.findall(trusted_text)}
        trust.domains = {match.casefold() for match in _DOMAIN_TOKEN.findall(trusted_text)}
        trust.numbers = [digits for digits in map(_digits, _PHONE_TOKEN.findall(trusted_text))]
        own = db.query(models.EmailAccount.email, models.EmailAccount.username).filter(
            models.EmailAccount.user_id == user.id
        )
        for email, username in own:
            trust.emails.update(value.strip().casefold() for value in (email, username) if value and "@" in value)
        return trust

    def _email_trusted(self, entry: str) -> bool:
        """One recipient entry is trusted only if it holds exactly one trusted address."""
        if any(char in entry for char in "\r\n,;"):
            return False  # several addresses (or a header break) in one entry are never trusted
        parsed = getaddresses([entry])
        if len(parsed) != 1:
            return False
        address = parsed[0][1].strip().casefold()
        if address.count("@") != 1 or not _EMAIL_TOKEN.fullmatch(address):
            return False
        return address in self.emails or address.rsplit("@", 1)[-1] in self.domains

    def _number_trusted(self, number: str) -> bool:
        digits = _digits(number)
        return any(_same_number(digits, trusted) for trusted in self.numbers)

    def _conversation_trusted(self, db: Session, user: models.User, conversation_id: object) -> bool:
        conversation = (
            db.query(models.WhatsAppConversation)
            .filter(
                models.WhatsAppConversation.id == conversation_id,
                models.WhatsAppConversation.user_id == user.id,
            )
            .first()
        )
        if conversation is None:
            return True  # the tool itself refuses an unknown conversation
        title = (conversation.title or "").strip().casefold()
        if len(title) >= 3 and re.search(rf"(?<!\w){re.escape(title)}(?!\w)", self.trusted_text):
            return True
        return self._number_trusted(str(conversation.provider_chat_id or "").split("@", 1)[0])

    def untrusted_recipients(
        self, db: Session, user: models.User, tool_name: str, arguments: Mapping[str, object]
    ) -> list[str]:
        """The recipients of this call the user never named; empty when the call may go ahead."""
        untrusted: list[str] = []
        for name in RECIPIENT_ARGUMENTS.get(tool_name, ()):
            value = arguments.get(name)
            if value in (None, "", []):
                continue
            if name in ("to", "cc", "bcc"):
                values = list(value) if isinstance(value, (list, tuple, set)) else [value]
                untrusted += [str(item) for item in values if not self._email_trusted(str(item))]
            elif name == "phone_number":
                if not self._number_trusted(str(value)):
                    untrusted.append(str(value))
            elif name == "conversation_id":
                if not self._conversation_trusted(db, user, value):
                    untrusted.append(f"WhatsApp conversation {value}")
            elif str(value).casefold() not in self.trusted_text:
                untrusted.append(f"Teams chat {value}")
        return untrusted


def recipient_checker(
    db: Session, user: models.User, trusted_text: str | Callable[[], str]
) -> Callable[[str, Mapping[str, object]], list[str]]:
    """``(tool_name, arguments) -> untrusted recipients`` for one step.

    ``trusted_text`` may be a callable, read at every send, so text the user adds while a
    reply runs (a chat steer) counts too. Trust is built on the first send and rebuilt when
    the text changed, so a step that sends nothing never queries the accounts.
    """
    built: dict[str, OutboundTrust] = {}

    def check(tool_name: str, arguments: Mapping[str, object]) -> list[str]:
        text = trusted_text() if callable(trusted_text) else trusted_text
        with database.exclusive_session(db):  # other tools of the same reply may be running
            if text not in built:
                built.clear()
                built[text] = OutboundTrust.build(db, user, text)
            return built[text].untrusted_recipients(db, user, tool_name, arguments)

    return check


def refusal_message(tool_name: str, recipients: list[str]) -> str:
    """The answer a call to a recipient the user never named gives the model."""
    return (
        f"BLOCKED: {tool_name} was not run because the user never named this recipient: "
        f"{', '.join(recipients)}. Janus only messages people the user named in their own messages or their own "
        "automation, or after the user approves the exact message. Nothing was sent. Ask the user to confirm the "
        "recipient in their next message. See the docs: tools.md#recipient-check."
    )


__all__ = [
    "RECIPIENT_ARGUMENTS",
    "RECIPIENT_TOOL_NAMES",
    "UNTRUSTED_RECIPIENT_REASON",
    "OutboundTrust",
    "recipient_checker",
    "refusal_message",
]
