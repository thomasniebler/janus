"""Cached model-written intent lines for skill suggestions.

Revision ID: d2f6a8c4e1b7
Revises: e4b7c2d9a1f3
Create Date: 2026-12-07 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d2f6a8c4e1b7"
down_revision: str | Sequence[str] | None = "e4b7c2d9a1f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create ``skill_suggestion_intents``."""
    op.create_table(
        "skill_suggestion_intents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("pattern_key", sa.String(length=32), nullable=False),
        sa.Column("intent", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "pattern_key", name="uq_skill_suggestion_intents_key"),
    )
    op.create_index("ix_skill_suggestion_intents_id", "skill_suggestion_intents", ["id"])
    op.create_index("ix_skill_suggestion_intents_user_id", "skill_suggestion_intents", ["user_id"])


def downgrade() -> None:
    """Drop ``skill_suggestion_intents``."""
    op.drop_index("ix_skill_suggestion_intents_user_id", table_name="skill_suggestion_intents")
    op.drop_index("ix_skill_suggestion_intents_id", table_name="skill_suggestion_intents")
    op.drop_table("skill_suggestion_intents")
