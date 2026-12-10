"""
Project database model.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import BigInteger, Column, String, Text, Integer, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    icon = Column(String(40), nullable=False, default="code")
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    visibility = Column(String(20), nullable=False, default="private")
    programming_language = Column(String(40), nullable=False, default="Python")
    template = Column(String(60), nullable=False, default="Blank Project")
    status = Column(String(20), nullable=False, default="active")
    current_revision = Column(Integer, nullable=False, default=1)
    source_type = Column(String(20), nullable=False, default="manual", server_default="manual")
    github_repository_id = Column(BigInteger, nullable=True, index=True)
    github_full_name = Column(String(320), nullable=True)
    github_branch = Column(String(120), nullable=True)
    imported_commit_sha = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    owner = relationship("User", back_populates="owned_projects")
    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")
    files = relationship("ProjectFile", back_populates="project", cascade="all, delete-orphan")
    debug_sessions = relationship("DebugSession", back_populates="project", cascade="all, delete-orphan")
    invitations = relationship("Invitation", back_populates="project", cascade="all, delete-orphan")
    revision_events = relationship("SourceRevisionEvent", back_populates="project", cascade="all, delete-orphan")
