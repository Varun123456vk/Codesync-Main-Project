"""
Pydantic schemas for Debug Sessions and Execution.
"""
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel
from app.models.debug_session import DebugStatus


class DebugSessionStart(BaseModel):
    file_id: UUID
    breakpoints: List[int] = []


class DebugEvaluateRequest(BaseModel):
    expression: str


class BreakpointsUpdate(BaseModel):
    breakpoints: List[int]


class RunCodeRequest(BaseModel):
    file_id: UUID


class RunCodeResponse(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    execution_ms: float
    timed_out: bool = False


class DebugSessionResponse(BaseModel):
    id: UUID
    session_code: str
    project_id: UUID
    file_id: UUID
    file_path: Optional[str] = None
    user_id: UUID
    started_by_name: Optional[str] = None
    source_hash: str
    source_revision: int
    status: DebugStatus
    process_id: Optional[int] = None
    current_line: Optional[int] = None
    output: str
    variables: Dict[str, Any] = {}
    call_stack: List[Dict[str, Any]] = []
    breakpoints: List[int] = []
    started_at: datetime
    ended_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class CodeChangeCheckResponse(BaseModel):
    is_stale: bool
    current_hash: str
    session_hash: str
    current_revision: int
    session_revision: int
    latest_updated_by: Optional[str] = None
    modified_file_path: Optional[str] = None
    message: str
