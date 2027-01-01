"""Topic knowledge: links between topics and entities, and entities the user keeps.

Revision ID: c4e8a2f6b1d9
Revises: e8b2d5f7a4c6
Create Date: 2027-01-01 07:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4e8a2f6b1d9"
down_revision: str | Sequence[str] | None = "e8b2d5f7a4c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema; entity pages already filed under a topic's page become links of that topic."""
    op.add_column("knowledge_entities", sa.Column("kept", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        "topic_knowledge",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("tracked_topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "entity_id", sa.Integer(), sa.ForeignKey("knowledge_entities.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("topic_id", "entity_id", name="uq_topic_knowledge_pair"),
    )
    for column in ("user_id", "topic_id", "entity_id"):
        op.create_index(op.f(f"ix_topic_knowledge_{column}"), "topic_knowledge", [column])
    op.execute(
        sa.text(
            """
            INSERT INTO topic_knowledge (user_id, topic_id, entity_id, created_at)
            SELECT DISTINCT child.user_id, parent.subject_id, child.subject_id, CURRENT_TIMESTAMP
            FROM wiki_pages AS child
            JOIN wiki_pages AS parent ON parent.id = child.parent_id AND parent.user_id = child.user_id
            JOIN tracked_topics ON tracked_topics.id = parent.subject_id
            JOIN knowledge_entities ON knowledge_entities.id = child.subject_id
            WHERE child.subject_type = 'entity' AND parent.subject_type = 'topic'
            """
        )
    )
    op.execute(sa.text("UPDATE knowledge_entities SET kept = true WHERE id IN (SELECT entity_id FROM topic_knowledge)"))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("topic_knowledge")
    op.drop_column("knowledge_entities", "kept")
