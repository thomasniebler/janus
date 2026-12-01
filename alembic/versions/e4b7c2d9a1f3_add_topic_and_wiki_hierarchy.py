"""Add a parent to tracked topics and wiki pages, and group topics.

Revision ID: e4b7c2d9a1f3
Revises: c7e3a9d1f4b2
Create Date: 2026-12-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4b7c2d9a1f3"
down_revision: str | Sequence[str] | None = "c7e3a9d1f4b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    """Upgrade schema."""
    topic_columns = _columns("tracked_topics")
    with op.batch_alter_table("tracked_topics") as batch_op:
        if "parent_id" not in topic_columns:
            batch_op.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                "fk_tracked_topics_parent_id", "tracked_topics", ["parent_id"], ["id"], ondelete="SET NULL"
            )
            batch_op.create_index("ix_tracked_topics_parent_id", ["parent_id"], unique=False)
        if "is_group" not in topic_columns:
            batch_op.add_column(sa.Column("is_group", sa.Boolean(), server_default="0", nullable=False))
    if "parent_id" not in _columns("wiki_pages"):
        with op.batch_alter_table("wiki_pages") as batch_op:
            batch_op.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                "fk_wiki_pages_parent_id", "wiki_pages", ["parent_id"], ["id"], ondelete="SET NULL"
            )
            batch_op.create_index("ix_wiki_pages_parent_id", ["parent_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("wiki_pages") as batch_op:
        batch_op.drop_index("ix_wiki_pages_parent_id")
        batch_op.drop_constraint("fk_wiki_pages_parent_id", type_="foreignkey")
        batch_op.drop_column("parent_id")
    with op.batch_alter_table("tracked_topics") as batch_op:
        batch_op.drop_index("ix_tracked_topics_parent_id")
        batch_op.drop_constraint("fk_tracked_topics_parent_id", type_="foreignkey")
        batch_op.drop_column("is_group")
        batch_op.drop_column("parent_id")
