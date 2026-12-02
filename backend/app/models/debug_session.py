"""
Debug Session database model.
Records source_hash and revision snapshot at the start of each execution/debug session.
"""
import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class DebugStatus(str, enum.Enum):
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    COMPLETED = "completed"
    ERROR = "error"


class DebugSession(Base):
    __tablename__ = "debug_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    session_code = Column(String(24), nullable=False, default="DS-001")
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id = Column(UUID(as_uuid=True), ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # Snapshot at execution start for code-change awareness
    source_hash = Column(String(64), nullable=False)
    source_revision = Column(Integer, nullable=False, default=1)

    status = Column(
        SQLEnum(DebugStatus, values_callable=lambda e: [m.value for m in e]),
        default=DebugStatus.RUNNING,
        nullable=False,
    )
    process_id = Column(Integer, nullable=True)
    current_line = Column(Integer, nullable=True)
    output = Column(Text, default="", nullable=False)
    variables_json = Column(Text, default="{}", nullable=False)
    call_stack_json = Column(Text, default="[]", nullable=False)
    breakpoints_json = Column(Text, default="[]", nullable=False)

    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    ended_at = Column(DateTime(timezone=True), nullable=True)

    project = relationship("Project", back_populates="debug_sessions")
    file = relationship("ProjectFile", back_populates="debug_sessions")
    user = relationship("User", back_populates="debug_sessions")
