"""The notification gate: a daily limit beside the quiet hours, and the messages it held back.

Revision ID: c5e9a3f7d1b4
Revises: e4a8c2f6b0d3
Create Date: 2027-01-01 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e9a3f7d1b4"
down_revision: str | Sequence[str] | None = "e4a8c2f6b0d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; stored preferences keep their quiet hours and get the default limit."""
    with op.batch_alter_table("push_preferences") as batch:
        batch.add_column(sa.Column("daily_limit", sa.Integer(), nullable=False, server_default="30"))
        batch.add_column(sa.Column("sent_day", sa.Date(), nullable=True))
        batch.add_column(sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_table(
        "held_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("origin", sa.String(), nullable=False, server_default="Janus"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_held_messages_id", "held_messages", ["id"])
    op.create_index("ix_held_messages_user_id", "held_messages", ["user_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("held_messages")
    with op.batch_alter_table("push_preferences") as batch:
        batch.drop_column("sent_count")
        batch.drop_column("sent_day")
        batch.drop_column("daily_limit")
