"""
Pydantic schemas for Projects, Memberships, and Invitations.
"""
from uuid import UUID
from datetime import datetime
from typing import Any, Dict, Optional, List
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


class OwnershipTransferRequest(BaseModel):
    new_owner_user_id: UUID


class ProjectMemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    username: str
    email: str
    role: MemberRole
    invited_by: Optional[UUID] = None
    invited_by_name: Optional[str] = None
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
    owner_name: Optional[str] = None
    owner_supabase_user_id: Optional[UUID] = None
    visibility: str
    programming_language: str
    template: str
    status: str
    current_revision: int
    source_type: str = "manual"
    github_repository_id: Optional[int] = None
    github_full_name: Optional[str] = None
    github_branch: Optional[str] = None
    imported_commit_sha: Optional[str] = None
    user_role: Optional[MemberRole] = None
    collaborators: List[CollaboratorBrief] = []
    file_count: int = 0
    last_accessed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class InvitationCreate(BaseModel):
    email: EmailStr
    role: MemberRole = MemberRole.EDITOR
    project_id: Optional[UUID] = None
    assigned_project_ids: List[UUID] = Field(default_factory=list)


class InvitationAcceptRequest(BaseModel):
    token: Optional[str] = None


class InvitationPreviewResponse(BaseModel):
    id: UUID
    workspace_id: Optional[UUID] = None
    project_id: Optional[UUID]
    assigned_project_ids: List[UUID] = Field(default_factory=list)
    project_name: str
    project_description: Optional[str] = None
    owner_name: str
    owner_email: Optional[str] = None
    invited_email: EmailStr
    invited_supabase_user_id: Optional[UUID] = None
    assigned_role: MemberRole
    status: str
    created_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    responded_at: Optional[datetime] = None
    email_matches: bool = False
    can_accept: bool = False
    reason: Optional[str] = None


class InvitationResponse(BaseModel):
    id: UUID
    workspace_id: Optional[UUID] = None
    project_id: Optional[UUID]
    assigned_project_ids: List[UUID] = Field(default_factory=list)
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    owner_name: Optional[str] = None
    owner_email: Optional[str] = None
    email: EmailStr
    invited_email: EmailStr
    invited_supabase_user_id: Optional[UUID] = None
    role: MemberRole
    assigned_role: MemberRole
    status: str
    invited_by: UUID
    inviter_id: UUID
    invited_by_name: Optional[str] = None
    accepted_at: Optional[datetime] = None
    responded_at: Optional[datetime] = None
    created_at: datetime
    expires_at: Optional[datetime]
    invite_url: Optional[str] = None
    email_dispatched: bool = False
    email_delivery_status: str = "not_configured"
    email_provider: Optional[str] = None
    email_delivery_error: Optional[str] = None
    email_sent_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class NotificationResponse(BaseModel):
    id: UUID
    recipient_user_id: UUID
    actor_user_id: Optional[UUID] = None
    actor_name: Optional[str] = None
    project_id: Optional[UUID] = None
    project_name: Optional[str] = None
    invitation_id: Optional[UUID] = None
    invitation_status: Optional[str] = None
    event_type: str
    title: str
    description: str
    action_url: Optional[str] = None
    meta: Dict[str, Any] = {}
    is_read: bool = False
    read_at: Optional[datetime] = None
    created_at: datetime


class ActivityEventResponse(BaseModel):
    id: UUID
    actor_user_id: Optional[UUID] = None
    actor_name: str
    project_id: UUID
    project_name: str
    event_type: str
    target_user_id: Optional[UUID] = None
    target_user_name: Optional[str] = None
    description: str
    meta: Dict[str, Any] = {}
    created_at: datetime
