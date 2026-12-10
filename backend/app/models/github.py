"""
Database models for GitHub OAuth integration metadata and synchronized repositories.
Provider access tokens are NEVER stored in plaintext in PostgreSQL.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from app.db.database import Base


class GitHubConnection(Base):
    __tablename__ = "github_connections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    supabase_user_id = Column(UUID(as_uuid=True), unique=True, nullable=False, index=True)
    github_user_id = Column(BigInteger, nullable=False)
    github_login = Column(String(100), nullable=False)
    github_name = Column(String(200), nullable=True)
    github_avatar_url = Column(String(500), nullable=True)
    granted_scopes = Column(String(300), nullable=False, default="")
    private_repo_access = Column(Boolean, nullable=False, default=False)
    encrypted_access_token = Column(Text, nullable=True)
    token_updated_at = Column(DateTime(timezone=True), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    disconnected_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class GitHubRepository(Base):
    __tablename__ = "github_repositories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    supabase_user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    github_repository_id = Column(BigInteger, nullable=False, index=True)
    github_owner = Column(String(120), nullable=False)
    github_owner_avatar_url = Column(String(500), nullable=True)
    repository_name = Column(String(200), nullable=False)
    full_name = Column(String(320), nullable=False)
    description = Column(Text, nullable=True)
    html_url = Column(String(500), nullable=False)
    clone_url = Column(String(500), nullable=False)
    default_branch = Column(String(120), nullable=False, default="main")
    language = Column(String(80), nullable=True)
    visibility = Column(String(30), nullable=False, default="public")
    is_private = Column(Boolean, nullable=False, default=False)
    is_fork = Column(Boolean, nullable=False, default=False)
    relationship_type = Column(String(30), nullable=False, default="owner")
    stargazers_count = Column(Integer, nullable=False, default=0)
    forks_count = Column(Integer, nullable=False, default=0)
    pushed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=True)
    last_synced_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint(
            "supabase_user_id",
            "github_repository_id",
            name="uq_github_repos_user_repo",
        ),
    )


class GitHubOAuthState(Base):
    """Short-lived single-use CSRF state for GitHub OAuth authorization."""
    __tablename__ = "github_oauth_states"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    supabase_user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    state_token_hash = Column(String(64), unique=True, nullable=False, index=True)
    scopes = Column(String(300), nullable=False, default="")
    redirect_to = Column(String(500), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
