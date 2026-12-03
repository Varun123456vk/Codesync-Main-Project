"""owner_controlled_invitations

Revision ID: 9a3f8c2d1e04
Revises: 46bcbdcfc8fe
Create Date: 2026-12-04 00:35:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "9a3f8c2d1e04"
down_revision: Union[str, None] = "46bcbdcfc8fe"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Track inviter attribution on accepted memberships
    op.add_column(
        "project_members",
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_project_members_invited_by",
        "project_members",
        "users",
        ["invited_by"],
        ["id"],
        ondelete="SET NULL",
    )

    # 2. Migrate `invitations` -> `project_invitations` with token hash & accepted_at
    op.rename_table("invitations", "project_invitations")
    op.alter_column("project_invitations", "email", new_column_name="invited_email")
    op.alter_column("project_invitations", "role", new_column_name="assigned_role")
    op.add_column(
        "project_invitations",
        sa.Column("invitation_token_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "project_invitations",
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.execute(
        "UPDATE project_invitations SET status = 'revoked' WHERE status = 'cancelled'"
    )

    op.create_index(
        "ix_project_invitations_token_hash",
        "project_invitations",
        ["invitation_token_hash"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_project_invitations_token_hash", table_name="project_invitations")
    op.drop_column("project_invitations", "accepted_at")
    op.drop_column("project_invitations", "invitation_token_hash")
    op.alter_column("project_invitations", "assigned_role", new_column_name="role")
    op.alter_column("project_invitations", "invited_email", new_column_name="email")
    op.rename_table("project_invitations", "invitations")

    op.drop_constraint("fk_project_members_invited_by", "project_members", type_="foreignkey")
    op.drop_column("project_members", "invited_by")
