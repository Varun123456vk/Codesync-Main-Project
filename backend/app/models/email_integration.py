"""
Database models for personal Email Integrations (Gmail & Outlook OAuth 2.0)
and single-use OAuth 2.0 state/PKCE records.
OAuth access and refresh tokens are encrypted at rest before persistence and NEVER returned by APIs.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class EmailIntegration(Base):
    __tablename__ = "email_integrations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supabase_user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    provider = Column(String(30), nullable=False, index=True)  # "gmail" | "outlook"
    email_address = Column(String(255), nullable=False)
    display_name = Column(String(200), nullable=True)
    provider_user_id = Column(String(255), nullable=True)

    # Fernet-encrypted OAuth credentials (NEVER exposed in schemas or logs)
    access_token_encrypted = Column(Text, nullable=True)
    refresh_token_encrypted = Column(Text, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)

    scopes = Column(ARRAY(Text), nullable=False, default=list)
    connection_status = Column(
        String(40), nullable=False, default="connected", index=True
    )  # connected | expired | auth_failed | disconnected
    last_error = Column(Text, nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    connected_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    disconnected_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User")

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "provider",
            "email_address",
            name="uq_email_integrations_user_provider_email",
        ),
        Index("ix_email_integrations_user_provider", "user_id", "provider"),
    )


class EmailOAuthState(Base):
    """Single-use CSRF/PKCE state store for Google & Microsoft OAuth 2.0 flows."""

    __tablename__ = "email_oauth_states"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    state_hash = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supabase_user_id = Column(UUID(as_uuid=True), nullable=False)
    provider = Column(String(30), nullable=False)
    code_verifier_encrypted = Column(Text, nullable=True)
    redirect_after = Column(String(500), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
