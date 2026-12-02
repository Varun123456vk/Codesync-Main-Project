"""
File database model with revision tracking and SHA-256 content hash.
"""
import uuid
import hashlib
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


def compute_sha256(text_content: str) -> str:
    """Computes SHA-256 hexadecimal hash for file contents."""
    return hashlib.sha256(text_content.encode("utf-8")).hexdigest()


class ProjectFile(Base):
    __tablename__ = "files"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    path = Column(String(500), nullable=False)
    language = Column(String(40), nullable=False, default="python")
    content = Column(Text, nullable=False, default="")
    content_hash = Column(String(64), nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    last_modified_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("project_id", "path", name="uq_project_file_path"),
    )

    project = relationship("Project", back_populates="files")
    debug_sessions = relationship("DebugSession", back_populates="file", cascade="all, delete-orphan")
    revision_events = relationship("SourceRevisionEvent", back_populates="file", cascade="all, delete-orphan")
