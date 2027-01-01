"""Mail conversations: the thread of a stored mail, and the mail the user sent.

Revision ID: e4a8c2f6b0d3
Revises: a6c2e8f4b1d9
Create Date: 2027-01-01 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4a8c2f6b0d3"
down_revision: str | Sequence[str] | None = "a6c2e8f4b1d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; mail stored earlier kept no thread headers and stays without a conversation."""
    op.add_column("emails", sa.Column("conversation_key", sa.String(), nullable=True))
    op.create_index("ix_emails_conversation_key", "emails", ["conversation_key"])
    op.create_table(
        "sent_mails",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("email_accounts.id"), nullable=False),
        sa.Column("message_id", sa.String(), nullable=False),
        sa.Column("conversation_key", sa.String(), nullable=True),
        sa.Column("recipients", sa.String(), nullable=False, server_default=""),
        sa.Column("subject", sa.String(), nullable=False, server_default=""),
        sa.Column("snippet", sa.String(), nullable=False, server_default=""),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
        sa.Column("asks", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("settled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("account_id", "message_id", name="uq_sent_mail_account_message"),
    )
    op.create_index("ix_sent_mails_id", "sent_mails", ["id"])
    op.create_index("ix_sent_mails_account_id", "sent_mails", ["account_id"])
    op.create_index("ix_sent_mails_conversation_key", "sent_mails", ["conversation_key"])
    op.create_index("ix_sent_mails_sent_at", "sent_mails", ["sent_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("sent_mails")
    op.drop_index("ix_emails_conversation_key", table_name="emails")
    op.drop_column("emails", "conversation_key")
