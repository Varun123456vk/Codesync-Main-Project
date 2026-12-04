"""
Pydantic schemas for File operations, revision tracking, snapshots, and diffs.
"""
from uuid import UUID
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class FileCreate(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    language: Optional[str] = None
    content: str = ""
    file_type: str = "text"  # text | folder


class FolderCreate(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)


class FileUpdate(BaseModel):
    content: Optional[str] = None
    new_path: Optional[str] = Field(None, min_length=1, max_length=500)
    path: Optional[str] = Field(None, min_length=1, max_length=500)
    last_known_revision: Optional[int] = None
    change_summary: Optional[str] = None


class FileRename(BaseModel):
    new_path: str = Field(..., min_length=1, max_length=500)


class FileResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    path: str
    parent_dir: str = ""
    file_type: str = "text"
    language: str
    content: str
    content_hash: str
    file_size: int = 0
    storage_path: Optional[str] = None
    mime_type: Optional[str] = None
    revision: int
    updated_by: Optional[UUID] = None
    last_modified_by: Optional[UUID] = None
    last_modified_by_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DiagnosticItem(BaseModel):
    file_path: str
    line: int = 1
    column: int = 1
    severity: str = "error"  # error | warning
    message: str
    source: str = "syntax"


class DiagnosticsRequest(BaseModel):
    file_id: Optional[UUID] = None
    file_path: Optional[str] = None
    content: Optional[str] = None


class DiagnosticsResponse(BaseModel):
    diagnostics: List[DiagnosticItem]


class RevisionEventResponse(BaseModel):
    id: UUID
    project_id: UUID
    file_id: UUID
    file_path: Optional[str] = None
    revision: int
    updated_by: Optional[UUID]
    updated_by_name: Optional[str] = None
    change_summary: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DiffLine(BaseModel):
    type: str  # "context" | "removed" | "added"
    old_line: Optional[int] = None
    new_line: Optional[int] = None
    content: str


class FileDiffResponse(BaseModel):
    file_id: UUID
    file_path: str
    from_revision: int
    to_revision: int
    updated_by_name: Optional[str] = None
    added_count: int
    removed_count: int
    lines: List[DiffLine]
    previous_content: str
    latest_content: str
