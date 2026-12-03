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
    language: str
    content: str
    content_hash: str
    revision: int
    updated_by: Optional[UUID] = None
    last_modified_by: Optional[UUID] = None
    last_modified_by_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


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
