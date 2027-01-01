"""Knowledge groups: headings in the list of knowledge, suggestions for them, and entries put away.

Revision ID: f5a9c3e7d2b4
Revises: c4e8a2f6b1d9
Create Date: 2027-01-01 08:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f5a9c3e7d2b4"
down_revision: str | Sequence[str] | None = "c4e8a2f6b1d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _user_id() -> sa.Column:
    return sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    """Upgrade schema; nothing is grouped or put away."""
    op.create_table(
        "knowledge_groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user_id(),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "name", name="uq_knowledge_groups_name"),
    )
    op.create_index("ix_knowledge_groups_user_id", "knowledge_groups", ["user_id"])
    op.create_table(
        "knowledge_group_suggestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user_id(),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(80), nullable=True),
        sa.Column("entity_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_knowledge_group_suggestions_user_id", "knowledge_group_suggestions", ["user_id"])
    with op.batch_alter_table("knowledge_entities") as batch_op:
        batch_op.add_column(sa.Column("group_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("put_away", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column("sorted_at", sa.DateTime(), nullable=True))
        batch_op.create_foreign_key(
            "fk_knowledge_entities_group_id", "knowledge_groups", ["group_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_index("ix_knowledge_entities_group_id", ["group_id"])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("knowledge_entities") as batch_op:
        batch_op.drop_index("ix_knowledge_entities_group_id")
        batch_op.drop_constraint("fk_knowledge_entities_group_id", type_="foreignkey")
        for column in ("sorted_at", "put_away", "group_id"):
            batch_op.drop_column(column)
    op.drop_table("knowledge_group_suggestions")
    op.drop_table("knowledge_groups")
