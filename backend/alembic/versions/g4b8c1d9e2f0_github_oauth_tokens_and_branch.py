"""Add GitHub encrypted OAuth token storage, oauth states, and project github_branch.

Revision ID: g4b8c1d9e2f0
Revises: f8a1c3d5e902
Create Date: 2026-12-10 21:20:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "g4b8c1d9e2f0"
down_revision: Union[str, None] = "f8a1c3d5e902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("github_connections", sa.Column("encrypted_access_token", sa.Text(), nullable=True))
    op.add_column("github_connections", sa.Column("token_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("projects", sa.Column("github_branch", sa.String(length=120), nullable=True))

    op.create_table(
        "github_oauth_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("supabase_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state_token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("scopes", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("redirect_to", sa.String(length=500), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_github_oauth_states_user", "github_oauth_states", ["supabase_user_id"])
    op.create_index("ix_github_oauth_states_hash", "github_oauth_states", ["state_token_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_github_oauth_states_hash", table_name="github_oauth_states")
    op.drop_index("ix_github_oauth_states_user", table_name="github_oauth_states")
    op.drop_table("github_oauth_states")
    op.drop_column("projects", "github_branch")
    op.drop_column("github_connections", "token_updated_at")
    op.drop_column("github_connections", "encrypted_access_token")
