"""Add notifications, activity_events, project_recent_access, user preferences, and invitation email delivery tracking.

Revision ID: b4d9f1c2e780
Revises: 9a3f8c2d1e04
Create Date: 2026-12-04 10:16:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "b4d9f1c2e780"
down_revision: Union[str, None] = "9a3f8c2d1e04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("preferences", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
    )

    op.add_column(
        "project_invitations",
        sa.Column("email_delivery_status", sa.String(length=30), nullable=False, server_default="not_configured"),
    )
    op.add_column("project_invitations", sa.Column("email_provider", sa.String(length=40), nullable=True))
    op.add_column("project_invitations", sa.Column("email_provider_id", sa.String(length=120), nullable=True))
    op.add_column("project_invitations", sa.Column("email_delivery_error", sa.Text(), nullable=True))
    op.add_column("project_invitations", sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_project_invitations_email_provider_id", "project_invitations", ["email_provider_id"])

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True),
        sa.Column("invitation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("project_invitations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("action_url", sa.String(length=300), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_notifications_recipient_user_id", "notifications", ["recipient_user_id"])
    op.create_index("ix_notifications_event_type", "notifications", ["event_type"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])

    op.create_table(
        "activity_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("target_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_activity_events_project_id", "activity_events", ["project_id"])
    op.create_index("ix_activity_events_event_type", "activity_events", ["event_type"])
    op.create_index("ix_activity_events_created_at", "activity_events", ["created_at"])

    op.create_table(
        "project_recent_access",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("user_id", "project_id", name="uq_project_recent_user_project"),
    )
    op.create_index("ix_project_recent_access_user_id", "project_recent_access", ["user_id"])
    op.create_index("ix_project_recent_access_project_id", "project_recent_access", ["project_id"])
    op.create_index("ix_project_recent_access_last_accessed_at", "project_recent_access", ["last_accessed_at"])


def downgrade() -> None:
    op.drop_table("project_recent_access")
    op.drop_table("activity_events")
    op.drop_table("notifications")
    op.drop_index("ix_project_invitations_email_provider_id", table_name="project_invitations")
    op.drop_column("project_invitations", "email_sent_at")
    op.drop_column("project_invitations", "email_delivery_error")
    op.drop_column("project_invitations", "email_provider_id")
    op.drop_column("project_invitations", "email_provider")
    op.drop_column("project_invitations", "email_delivery_status")
    op.drop_column("users", "preferences")
