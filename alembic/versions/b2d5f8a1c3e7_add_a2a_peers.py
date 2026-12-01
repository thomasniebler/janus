"""Add A2A peers (inbound) and pairing credentials for remote agents (outbound).

Revision ID: b2d5f8a1c3e7
Revises: a1c4e7b9d2f6
Create Date: 2026-12-01 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2d5f8a1c3e7"
down_revision: str | Sequence[str] | None = "a1c4e7b9d2f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    inspector = sa.inspect(op.get_bind())
    tables = inspector.get_table_names()
    if "a2a_peers" not in tables:
        op.create_table(
            "a2a_peers",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("secret_hash", sa.String(length=64), nullable=False),
            sa.Column("secret_prefix", sa.String(length=16), nullable=False),
            sa.Column("enabled", sa.Boolean(), server_default="1", nullable=False),
            sa.Column("allowed_tool_ids", sa.JSON(), nullable=False),
            sa.Column("last_token_at", sa.DateTime(), nullable=True),
            sa.Column("last_request_at", sa.DateTime(), nullable=True),
            sa.Column("request_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_a2a_peers_id"), "a2a_peers", ["id"], unique=False)
        op.create_index(op.f("ix_a2a_peers_user_id"), "a2a_peers", ["user_id"], unique=False)
        op.create_index(op.f("ix_a2a_peers_secret_hash"), "a2a_peers", ["secret_hash"], unique=True)
    if "a2a_peer_tokens" not in tables:
        op.create_table(
            "a2a_peer_tokens",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("peer_id", sa.Integer(), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["peer_id"], ["a2a_peers.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_a2a_peer_tokens_id"), "a2a_peer_tokens", ["id"], unique=False)
        op.create_index(op.f("ix_a2a_peer_tokens_peer_id"), "a2a_peer_tokens", ["peer_id"], unique=False)
        op.create_index(op.f("ix_a2a_peer_tokens_token_hash"), "a2a_peer_tokens", ["token_hash"], unique=True)
        op.create_index(op.f("ix_a2a_peer_tokens_expires_at"), "a2a_peer_tokens", ["expires_at"], unique=False)
    columns = {column["name"] for column in inspector.get_columns("a2a_agents")}
    with op.batch_alter_table("a2a_agents") as batch:
        if "encrypted_pairing_secret" not in columns:
            batch.add_column(sa.Column("encrypted_pairing_secret", sa.Text(), nullable=True))
        if "encrypted_access_token" not in columns:
            batch.add_column(sa.Column("encrypted_access_token", sa.Text(), nullable=True))
        if "access_token_expires_at" not in columns:
            batch.add_column(sa.Column("access_token_expires_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema (peers and their tokens are dropped)."""
    with op.batch_alter_table("a2a_agents") as batch:
        batch.drop_column("access_token_expires_at")
        batch.drop_column("encrypted_access_token")
        batch.drop_column("encrypted_pairing_secret")
    op.drop_table("a2a_peer_tokens")
    op.drop_table("a2a_peers")
