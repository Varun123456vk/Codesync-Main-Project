"""Add workspace_id, assigned_project_ids, invited_supabase_user_id, and workspace_members table with RLS.

Revision ID: c7e2b9a4d510
Revises: a3d7f9b2c104
Create Date: 2026-12-04 16:15:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c7e2b9a4d510"
down_revision: Union[str, None] = "a3d7f9b2c104"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "project_invitations",
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column(
        "project_invitations",
        sa.Column(
            "assigned_project_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
            server_default=sa.text("'{}'::uuid[]"),
        ),
    )
    op.add_column(
        "project_invitations",
        sa.Column("invited_supabase_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        """
        UPDATE project_invitations
        SET workspace_id = invited_by
        WHERE workspace_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE project_invitations
        SET assigned_project_ids = ARRAY[project_id]
        WHERE project_id IS NOT NULL AND cardinality(assigned_project_ids) = 0
        """
    )
    op.create_index(
        "ix_project_invitations_workspace_id",
        "project_invitations",
        ["workspace_id"],
    )
    op.create_index(
        "ix_project_invitations_invited_supabase_user_id",
        "project_invitations",
        ["invited_supabase_user_id"],
    )

    op.create_table(
        "workspace_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "role",
            postgresql.ENUM("owner", "admin", "editor", "viewer", name="memberrole", create_type=False),
            nullable=False,
            server_default="editor",
        ),
        sa.Column(
            "invited_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=True,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member_user"),
    )
    op.create_index("ix_workspace_members_workspace_id", "workspace_members", ["workspace_id"])
    op.create_index("ix_workspace_members_user_id", "workspace_members", ["user_id"])

    op.execute("ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
                DROP POLICY IF EXISTS codesync_workspace_members_select ON workspace_members;
                CREATE POLICY codesync_workspace_members_select ON workspace_members
                    FOR SELECT
                    USING (
                        user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
                        OR workspace_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
                    );
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
                DROP POLICY IF EXISTS codesync_workspace_members_select ON workspace_members;
            END IF;
        END $$;
        """
    )
    op.execute("ALTER TABLE workspace_members DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_workspace_members_user_id", table_name="workspace_members")
    op.drop_index("ix_workspace_members_workspace_id", table_name="workspace_members")
    op.drop_table("workspace_members")
    op.drop_index("ix_project_invitations_invited_supabase_user_id", table_name="project_invitations")
    op.drop_index("ix_project_invitations_workspace_id", table_name="project_invitations")
    op.drop_column("project_invitations", "invited_supabase_user_id")
    op.drop_column("project_invitations", "assigned_project_ids")
    op.drop_column("project_invitations", "workspace_id")
