"""Create email_integrations and email_oauth_states tables with Supabase RLS policies.

Revision ID: a3d7f9b2c104
Revises: e1b2c4d6f890
Create Date: 2026-12-04 13:35:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a3d7f9b2c104"
down_revision: Union[str, None] = "e1b2c4d6f890"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_integrations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("supabase_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("email_address", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=True),
        sa.Column("provider_user_id", sa.String(length=255), nullable=True),
        sa.Column("access_token_encrypted", sa.Text(), nullable=True),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "scopes",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column(
            "connection_status",
            sa.String(length=40),
            nullable=False,
            server_default="connected",
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "connected_at",
            sa.DateTime(timezone=True),
            nullable=True,
            server_default=sa.text("now()"),
        ),
        sa.Column("disconnected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "user_id",
            "provider",
            "email_address",
            name="uq_email_integrations_user_provider_email",
        ),
    )
    op.create_index("ix_email_integrations_id", "email_integrations", ["id"])
    op.create_index("ix_email_integrations_user_id", "email_integrations", ["user_id"])
    op.create_index("ix_email_integrations_supabase_user_id", "email_integrations", ["supabase_user_id"])
    op.create_index("ix_email_integrations_provider", "email_integrations", ["provider"])
    op.create_index("ix_email_integrations_connection_status", "email_integrations", ["connection_status"])
    op.create_index(
        "ix_email_integrations_user_provider",
        "email_integrations",
        ["user_id", "provider"],
    )

    op.create_table(
        "email_oauth_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("state_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("supabase_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=True),
        sa.Column("redirect_after", sa.String(length=500), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_email_oauth_states_state_hash", "email_oauth_states", ["state_hash"])
    op.create_index("ix_email_oauth_states_user_id", "email_oauth_states", ["user_id"])
    op.create_index("ix_email_oauth_states_expires_at", "email_oauth_states", ["expires_at"])

    op.execute("ALTER TABLE email_integrations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE email_oauth_states ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
                DROP POLICY IF EXISTS codesync_email_integrations_owner ON email_integrations;
                CREATE POLICY codesync_email_integrations_owner ON email_integrations
                    FOR ALL
                    USING (supabase_user_id = auth.uid())
                    WITH CHECK (supabase_user_id = auth.uid());

                DROP POLICY IF EXISTS codesync_email_oauth_states_owner ON email_oauth_states;
                CREATE POLICY codesync_email_oauth_states_owner ON email_oauth_states
                    FOR ALL
                    USING (supabase_user_id = auth.uid())
                    WITH CHECK (supabase_user_id = auth.uid());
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
                DROP POLICY IF EXISTS codesync_email_oauth_states_owner ON email_oauth_states;
                DROP POLICY IF EXISTS codesync_email_integrations_owner ON email_integrations;
            END IF;
        END $$;
        """
    )
    op.execute("ALTER TABLE email_oauth_states DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE email_integrations DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_email_oauth_states_expires_at", table_name="email_oauth_states")
    op.drop_index("ix_email_oauth_states_user_id", table_name="email_oauth_states")
    op.drop_index("ix_email_oauth_states_state_hash", table_name="email_oauth_states")
    op.drop_table("email_oauth_states")

    op.drop_index("ix_email_integrations_user_provider", table_name="email_integrations")
    op.drop_index("ix_email_integrations_connection_status", table_name="email_integrations")
    op.drop_index("ix_email_integrations_provider", table_name="email_integrations")
    op.drop_index("ix_email_integrations_supabase_user_id", table_name="email_integrations")
    op.drop_index("ix_email_integrations_user_id", table_name="email_integrations")
    op.drop_index("ix_email_integrations_id", table_name="email_integrations")
    op.drop_table("email_integrations")
