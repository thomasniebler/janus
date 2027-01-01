"""The mail tool that says what waits for an answer, in both directions."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool

from janus.agent_toolboxes.shared import ToolContext, iso
from janus.mail import sent as mail_sent
from janus.services import mail_cards


def build_waiting_mail_tool(context: ToolContext) -> BaseTool:
    """Build ``list_waiting_mail``."""

    @tool("list_waiting_mail")
    def list_waiting_mail() -> dict[str, Any]:
        """Lists the mail that waits for an answer: what the user still owes, and what the user is waiting for.

        ``for_me`` is received mail of the last two weeks that needs the user's reply (ids work with
        get_email_detail). ``for_them`` is mail the user sent with a question that nobody answered for two days
        or more. Both are newest first and empty when nothing waits.
        """
        for_me = mail_cards.relevant(context.db, context.user.id)["needs_answer"]
        for_them = mail_sent.waiting_for_them(context.db, context.user.id)
        return {
            "for_me": [
                {
                    "id": mail["id"],
                    "sender": mail["sender"],
                    "subject": mail["subject"],
                    "received_at": iso(mail["received_at"]),
                    "priority": getattr(mail["priority"], "value", mail["priority"]),
                }
                for mail in for_me
            ],
            "for_them": [
                {
                    "recipients": row.recipients,
                    "subject": row.subject,
                    "snippet": row.snippet,
                    "sent_at": iso(row.sent_at),
                }
                for row in for_them
            ],
        }

    return list_waiting_mail
