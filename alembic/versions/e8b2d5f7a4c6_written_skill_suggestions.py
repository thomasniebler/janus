"""Skill suggestions hold the written skill; the user picks how often is enough.

Revision ID: e8b2d5f7a4c6
Revises: d3f7a1c9e5b2
Create Date: 2027-01-01 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8b2d5f7a4c6"
down_revision: str | Sequence[str] | None = "d3f7a1c9e5b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _pattern_table(name: str, *columns: sa.Column) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("pattern_key", sa.String(length=32), nullable=False),
        *columns,
        sa.UniqueConstraint("user_id", "pattern_key", name=f"uq_{name}_key"),
    )
    op.create_index(f"ix_{name}_id", name, ["id"])
    op.create_index(f"ix_{name}_user_id", name, ["user_id"])


def upgrade() -> None:
    """Create ``skill_suggestions``, add the user's threshold, and drop what only the tool-order patterns used."""
    op.create_table(
        "skill_suggestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("goal", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("extends_skill_id", sa.Integer(), nullable=True),
        sa.Column("message_ids", sa.JSON(), nullable=False),
        sa.Column("chats", sa.Integer(), nullable=False),
        sa.Column("last_asked_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_skill_suggestions_id", "skill_suggestions", ["id"])
    op.create_index("ix_skill_suggestions_user_id", "skill_suggestions", ["user_id"])
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("skill_suggestion_min_chats", sa.Integer(), nullable=False, server_default="5"))
    op.drop_table("skill_suggestion_intents")
    op.drop_table("skill_suggestion_dismissals")
    with op.batch_alter_table("agent_skills") as batch_op:
        batch_op.drop_column("source_routines")


def downgrade() -> None:
    """Bring the pattern tables back empty and drop the written suggestions."""
    with op.batch_alter_table("agent_skills") as batch_op:
        batch_op.add_column(sa.Column("source_routines", sa.JSON(), nullable=True))
    _pattern_table("skill_suggestion_dismissals", sa.Column("dismissed_at", sa.DateTime(), nullable=False))
    _pattern_table(
        "skill_suggestion_intents",
        sa.Column("intent", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("skill_suggestion_min_chats")
    op.drop_index("ix_skill_suggestions_user_id", table_name="skill_suggestions")
    op.drop_index("ix_skill_suggestions_id", table_name="skill_suggestions")
    op.drop_table("skill_suggestions")
