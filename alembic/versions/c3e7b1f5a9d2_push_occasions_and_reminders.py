"""Push notifications about replies, questions, tasks and mail, with reminders and quiet hours.

Adds ``push_preferences`` and, per device, the occasions its baseline covers and its reminders.

Revision ID: c3e7b1f5a9d2
Revises: a9c4e6b2d8f1
Create Date: 2027-01-01 13:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3e7b1f5a9d2"
down_revision: str | Sequence[str] | None = "a9c4e6b2d8f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; devices stored before know the inbox only, so nothing older is announced to them."""
    with op.batch_alter_table("push_subscriptions") as batch:
        batch.add_column(sa.Column("watched_occasions", sa.Text(), server_default='["inbox"]', nullable=False))
        batch.add_column(sa.Column("reminders", sa.Text(), server_default="{}", nullable=False))
    op.create_table(
        "push_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        *(
            sa.Column(name, sa.Boolean(), server_default="1", nullable=False)
            for name in ("replies", "questions", "tasks", "mail", "remind")
        ),
        sa.Column("quiet_start_hour", sa.Integer(), server_default="22", nullable=False),
        sa.Column("quiet_end_hour", sa.Integer(), server_default="7", nullable=False),
    )
    op.create_index("ix_push_preferences_user_id", "push_preferences", ["user_id"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_push_preferences_user_id", table_name="push_preferences")
    op.drop_table("push_preferences")
    with op.batch_alter_table("push_subscriptions") as batch:
        batch.drop_column("reminders")
        batch.drop_column("watched_occasions")
