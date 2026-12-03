"""
SQLAlchemy model and Pydantic schemas for sandboxed project code runs.
"""
import enum
import uuid
from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.database import Base


class RunStatus(str, enum.Enum):
    QUEUED = "queued"
    PREPARING = "preparing"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"
    TIMED_OUT = "timed_out"


class ProjectRun(Base):
    __tablename__ = "project_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    started_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    language = Column(String(40), nullable=False, default="nodejs")
    entry_file = Column(String(500), nullable=False)
    status = Column(String(20), nullable=False, default=RunStatus.QUEUED.value, index=True)
    exit_code = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Float, nullable=True)


class RunStartRequest(BaseModel):
    entry_file: str = Field(..., min_length=1, max_length=500)
    language: str = Field(default="nodejs", min_length=1, max_length=40)
    timeout_seconds: Optional[int] = Field(default=10, ge=1, le=30)


class RunResponse(BaseModel):
    run_id: uuid.UUID
    project_id: uuid.UUID
    started_by: Optional[uuid.UUID] = None
    language: str
    entry_file: str
    status: RunStatus
    exit_code: Optional[int] = None
    error_message: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_ms: Optional[float] = None
