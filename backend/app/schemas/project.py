"""
Pydantic schemas for Projects, Memberships, and Invitations.
"""
from uuid import UUID
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field
from app.models.user import MemberRole


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    icon: str = "code"
    visibility: str = "private"
    programming_language: str = "Python"
    template: str = "Blank Project"
    invite_emails: List[EmailStr] = []


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    icon: Optional[str] = None
    visibility: Optional[str] = None
    programming_language: Optional[str] = None
    status: Optional[str] = None


class ProjectMemberAdd(BaseModel):
    user_id: UUID
    role: MemberRole = MemberRole.EDITOR


class ProjectMemberUpdate(BaseModel):
    role: MemberRole


class ProjectMemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    username: str
    email: str
    role: MemberRole
    status: str = "Online"
    last_active: Optional[datetime] = None
    joined_at: datetime

    model_config = {"from_attributes": True}


class CollaboratorBrief(BaseModel):
    user_id: UUID
    name: str
    initials: str
    role: str


class ProjectResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    icon: str
    owner_id: UUID
    owner_supabase_user_id: Optional[UUID] = None
    visibility: str
    programming_language: str
    template: str
    status: str
    current_revision: int
    source_type: str = "manual"
    github_repository_id: Optional[int] = None
    github_full_name: Optional[str] = None
    imported_commit_sha: Optional[str] = None
    user_role: Optional[MemberRole] = None
    collaborators: List[CollaboratorBrief] = []
    file_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class InvitationCreate(BaseModel):
    email: EmailStr
    role: MemberRole = MemberRole.EDITOR
    project_id: Optional[UUID] = None


class InvitationResponse(BaseModel):
    id: UUID
    project_id: Optional[UUID]
    project_name: Optional[str] = None
    email: EmailStr
    role: MemberRole
    status: str
    invited_by: UUID
    invited_by_name: Optional[str] = None
    created_at: datetime
    expires_at: Optional[datetime]

    model_config = {"from_attributes": True}
