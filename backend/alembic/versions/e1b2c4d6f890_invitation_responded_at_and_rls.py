"""Add responded_at to project_invitations, composite lookup index, and guarded Supabase RLS policies.

Revision ID: e1b2c4d6f890
Revises: f8a1c3d5e902
Create Date: 2026-12-04 13:15:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "e1b2c4d6f890"
down_revision: Union[str, None] = "f8a1c3d5e902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RLS_TABLES = (
    "projects",
    "project_members",
    "project_invitations",
    "files",
    "notifications",
)


def upgrade() -> None:
    op.add_column(
        "project_invitations",
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE project_invitations
        SET responded_at = accepted_at
        WHERE accepted_at IS NOT NULL AND responded_at IS NULL
        """
    )
    op.create_index(
        "ix_project_invitations_project_email",
        "project_invitations",
        ["project_id", "invited_email"],
        unique=False,
    )

    for tbl in _RLS_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
                DROP POLICY IF EXISTS codesync_projects_select ON projects;
                CREATE POLICY codesync_projects_select ON projects
                    FOR SELECT
                    USING (
                        owner_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
                        OR id IN (
                            SELECT pm.project_id FROM project_members pm
                            JOIN users u ON u.id = pm.user_id
                            WHERE u.supabase_user_id = auth.uid()
                        )
                    );

                DROP POLICY IF EXISTS codesync_members_select ON project_members;
                CREATE POLICY codesync_members_select ON project_members
                    FOR SELECT
                    USING (
                        user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
                        OR project_id IN (
                            SELECT p.id FROM projects p
                            JOIN users u ON u.id = p.owner_id
                            WHERE u.supabase_user_id = auth.uid()
                        )
                    );

                DROP POLICY IF EXISTS codesync_invitations_access ON project_invitations;
                CREATE POLICY codesync_invitations_access ON project_invitations
                    FOR ALL
                    USING (
                        invited_by IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
                        OR lower(invited_email) = lower(coalesce(auth.jwt() ->> 'email', ''))
                        OR project_id IN (
                            SELECT p.id FROM projects p
                            JOIN users u ON u.id = p.owner_id
                            WHERE u.supabase_user_id = auth.uid()
                        )
                    );

                DROP POLICY IF EXISTS codesync_files_member_select ON files;
                CREATE POLICY codesync_files_member_select ON files
                    FOR SELECT
                    USING (
                        project_id IN (
                            SELECT p.id FROM projects p
                            JOIN users u ON u.id = p.owner_id
                            WHERE u.supabase_user_id = auth.uid()
                        )
                        OR project_id IN (
                            SELECT pm.project_id FROM project_members pm
                            JOIN users u ON u.id = pm.user_id
                            WHERE u.supabase_user_id = auth.uid()
                        )
                    );

                DROP POLICY IF EXISTS codesync_notifications_owner ON notifications;
                CREATE POLICY codesync_notifications_owner ON notifications
                    FOR ALL
                    USING (
                        recipient_user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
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
                DROP POLICY IF EXISTS codesync_notifications_owner ON notifications;
                DROP POLICY IF EXISTS codesync_files_member_select ON files;
                DROP POLICY IF EXISTS codesync_invitations_access ON project_invitations;
                DROP POLICY IF EXISTS codesync_members_select ON project_members;
                DROP POLICY IF EXISTS codesync_projects_select ON projects;
            END IF;
        END $$;
        """
    )
    for tbl in reversed(_RLS_TABLES):
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_project_invitations_project_email", table_name="project_invitations")
    op.drop_column("project_invitations", "responded_at")
