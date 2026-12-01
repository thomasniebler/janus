"""Add A2A answer tiers, peer questions with owner approval, and pending answers on the asking side.

Revision ID: c7e3a9d1f4b2
Revises: b2d5f8a1c3e7
Create Date: 2026-12-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7e3a9d1f4b2"
down_revision: str | Sequence[str] | None = "b2d5f8a1c3e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    inspector = sa.inspect(op.get_bind())
    tables = inspector.get_table_names()
    peer_columns = {column["name"] for column in inspector.get_columns("a2a_peers")}
    if "auto_tier" not in peer_columns:
        with op.batch_alter_table("a2a_peers") as batch:
            batch.add_column(sa.Column("auto_tier", sa.String(length=16), server_default="pointer", nullable=False))
    if "a2a_peer_questions" not in tables:
        op.create_table(
            "a2a_peer_questions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("peer_id", sa.Integer(), nullable=False),
            sa.Column("delegation_id", sa.String(), nullable=False),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("auto_tier", sa.String(length=16), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("has_context", sa.Boolean(), nullable=True),
            sa.Column("pointer", sa.String(length=300), nullable=True),
            sa.Column("draft", sa.Text(), nullable=True),
            sa.Column("answer", sa.Text(), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("decided_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["peer_id"], ["a2a_peers.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_a2a_peer_questions_id"), "a2a_peer_questions", ["id"], unique=False)
        op.create_index(op.f("ix_a2a_peer_questions_user_id"), "a2a_peer_questions", ["user_id"], unique=False)
        op.create_index(op.f("ix_a2a_peer_questions_peer_id"), "a2a_peer_questions", ["peer_id"], unique=False)
        op.create_index(op.f("ix_a2a_peer_questions_status"), "a2a_peer_questions", ["status"], unique=False)
        op.create_index(
            op.f("ix_a2a_peer_questions_delegation_id"), "a2a_peer_questions", ["delegation_id"], unique=True
        )
    if "a2a_pending_answers" not in tables:
        op.create_table(
            "a2a_pending_answers",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("agent_id", sa.Integer(), nullable=False),
            sa.Column("remote_task_id", sa.String(length=200), nullable=False),
            sa.Column("prompt", sa.Text(), nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("next_check_at", sa.DateTime(), nullable=False),
            sa.Column("give_up_at", sa.DateTime(), nullable=False),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("delivered_conversation_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["agent_id"], ["a2a_agents.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_a2a_pending_answers_id"), "a2a_pending_answers", ["id"], unique=False)
        op.create_index(op.f("ix_a2a_pending_answers_user_id"), "a2a_pending_answers", ["user_id"], unique=False)
        op.create_index(op.f("ix_a2a_pending_answers_agent_id"), "a2a_pending_answers", ["agent_id"], unique=False)
        op.create_index(op.f("ix_a2a_pending_answers_status"), "a2a_pending_answers", ["status"], unique=False)
        op.create_index(
            op.f("ix_a2a_pending_answers_next_check_at"), "a2a_pending_answers", ["next_check_at"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema (questions and pending answers are dropped)."""
    op.drop_table("a2a_pending_answers")
    op.drop_table("a2a_peer_questions")
    with op.batch_alter_table("a2a_peers") as batch:
        batch.drop_column("auto_tier")
