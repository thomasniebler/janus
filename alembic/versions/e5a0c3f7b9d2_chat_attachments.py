"""Images and documents attached to chat messages.

* ``chat_attachments``: one row per uploaded file.
* ``conversation_message_attachments``: which messages show it.

Revision ID: e5a0c3f7b9d2
Revises: d4f9b2e6a8c1
Create Date: 2026-12-30 08:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5a0c3f7b9d2"
down_revision: str | Sequence[str] | None = "d4f9b2e6a8c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "chat_attachments",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(op.f("ix_chat_attachments_user_id"), "chat_attachments", ["user_id"])
    op.create_table(
        "conversation_message_attachments",
        sa.Column(
            "message_id",
            sa.Integer(),
            sa.ForeignKey("conversation_messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "attachment_id",
            sa.String(length=64),
            sa.ForeignKey("chat_attachments.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index(
        op.f("ix_conversation_message_attachments_attachment_id"), "conversation_message_attachments", ["attachment_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("conversation_message_attachments")
    op.drop_table("chat_attachments")
