"""Artifacts: what Janus made and the user keeps, with its versions.

Revision ID: b9e4c1d7a3f2
Revises: a7d2f4b8c1e6
Create Date: 2026-12-30 10:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b9e4c1d7a3f2"
down_revision: str | Sequence[str] | None = "a7d2f4b8c1e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "artifacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("tracked_topics.id", ondelete="SET NULL"), nullable=True),
        sa.Column("external_id", sa.String(200), nullable=True),
        sa.Column("external_url", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "external_id", name="uq_artifacts_user_external"),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_artifacts_user_id"), "artifacts", ["user_id"])
    op.create_index(op.f("ix_artifacts_topic_id"), "artifacts", ["topic_id"])
    op.create_table(
        "artifact_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("artifact_id", sa.Integer(), sa.ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column("image_id", sa.String(64), sa.ForeignKey("generated_images.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "definition_id", sa.Integer(), sa.ForeignKey("trigger_definitions.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("artifact_id", "number", name="uq_artifact_versions_number"),
    )
    for column in ("image_id", "conversation_id", "definition_id"):
        op.create_index(op.f(f"ix_artifact_versions_{column}"), "artifact_versions", [column])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("artifact_versions")
    op.drop_table("artifacts")
