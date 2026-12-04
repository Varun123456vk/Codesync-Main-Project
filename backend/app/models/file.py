"""
File and FileSnapshot database models with revision tracking, SHA-256 content hash,
and binary Yjs CRDT state persistence.
"""
import uuid
import hashlib
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    DateTime,
    ForeignKey,
    LargeBinary,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


def compute_sha256(text_content: str) -> str:
    """Computes SHA-256 hexadecimal hash for file contents."""
    return hashlib.sha256(text_content.encode("utf-8")).hexdigest()


def filename_from_path(path: str) -> str:
    clean = path.strip().lstrip("/")
    return clean.rsplit("/", 1)[-1] if "/" in clean else clean


def parent_dir_from_path(path: str) -> str:
    clean = path.strip().strip("/")
    return clean.rsplit("/", 1)[0] if "/" in clean else ""


class ProjectFile(Base):
    __tablename__ = "files"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False, default="")
    path = Column(String(500), nullable=False)
    parent_dir = Column(String(500), nullable=False, default="")
    file_type = Column(String(20), nullable=False, default="text")  # text | binary | folder
    language = Column(String(40), nullable=False, default="python")
    content = Column(Text, nullable=False, default="")
    content_hash = Column(String(64), nullable=False)
    file_size = Column(Integer, nullable=False, default=0)
    storage_path = Column(String(600), nullable=True)
    mime_type = Column(String(120), nullable=True)
    revision = Column(Integer, nullable=False, default=1)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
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
    snapshots = relationship("FileSnapshot", back_populates="file", cascade="all, delete-orphan")


class FileSnapshot(Base):
    __tablename__ = "file_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    file_id = Column(UUID(as_uuid=True), ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    revision = Column(Integer, nullable=False, default=1)
    yjs_state = Column(LargeBinary, nullable=True)
    text_content = Column(Text, nullable=False, default="")
    version_hash = Column(String(64), nullable=False)
    saved_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    file = relationship("ProjectFile", back_populates="snapshots")
