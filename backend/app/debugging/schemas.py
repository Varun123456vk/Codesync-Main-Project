"""
Pydantic validation schemas for Phase 6 collaborative CDP debugging WebSocket events.
"""
from typing import Any, List, Optional
from pydantic import BaseModel, Field


class BreakpointInput(BaseModel):
    file_path: str = Field(..., min_length=1, max_length=500)
    line: int = Field(..., ge=1, le=100000)


class StartDebugCommand(BaseModel):
    entry_file: str = Field(..., min_length=1, max_length=500)
    breakpoints: List[BreakpointInput] = Field(default_factory=list)


class BreakpointCommand(BaseModel):
    file_path: str = Field(..., min_length=1, max_length=500)
    line: int = Field(..., ge=1, le=100000)


class SelectStackFrameCommand(BaseModel):
    frame_id: Optional[str] = None
    frame_index: Optional[int] = Field(default=None, ge=0)


class RestartDebugCommand(BaseModel):
    entry_file: Optional[str] = Field(default=None, min_length=1, max_length=500)
    breakpoints: List[BreakpointInput] = Field(default_factory=list)


class RefreshSourceViewCommand(BaseModel):
    file_id: Optional[str] = None
    file_path: Optional[str] = None


class DismissCodeChangeCommand(BaseModel):
    session_id: Optional[str] = None


class SourceFileVersion(BaseModel):
    file_id: Optional[str] = None
    file_path: str
    original_hash: str
    current_hash: str
    modified_by: Optional[str] = None
    modified_by_user_id: Optional[str] = None
    modified_at: Optional[str] = None
    changed_line_range: Optional[dict[str, int]] = None


class DebugVariableNode(BaseModel):
    name: str
    value: str
    type: str
    subtype: Optional[str] = None
    expandable: bool = False
    children: List["DebugVariableNode"] = Field(default_factory=list)


DebugVariableNode.model_rebuild()


class DebugCallFrame(BaseModel):
    frame_id: str
    function_name: str
    file_path: str
    line: int
    column: int = 1
    scope_type: str = "local"


class DebugBreakpointState(BaseModel):
    file_path: str
    line: int
    verified: bool = True
    breakpoint_id: Optional[str] = None


class DebugSessionStatePayload(BaseModel):
    active: bool
    session_id: Optional[str] = None
    project_id: str
    entry_file: Optional[str] = None
    status: str  # idle | starting | running | paused | stopped | error
    owner_user_id: Optional[str] = None
    owner_name: Optional[str] = None
    current_file: Optional[str] = None
    current_line: Optional[int] = None
    selected_frame_id: Optional[str] = None
    error: Optional[str] = None
    breakpoints: List[DebugBreakpointState] = Field(default_factory=list)
    call_stack: List[DebugCallFrame] = Field(default_factory=list)
    variables: List[DebugVariableNode] = Field(default_factory=list)
    is_stale: bool = False
    stale_since: Optional[str] = None
    notification_dismissed: bool = False
    changed_files: List[SourceFileVersion] = Field(default_factory=list)
    tracked_file_count: int = 0
    extra: Optional[dict[str, Any]] = None
