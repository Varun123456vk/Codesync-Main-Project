"""
Pydantic schemas for GitHub OAuth integration, repository metadata, and project import.
"""
from datetime import datetime
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field

from app.schemas.project import ProjectResponse


class GitHubSyncRequest(BaseModel):
    provider_token: str = Field(..., min_length=1, max_length=500)


class GitHubImportRequest(BaseModel):
    provider_token: Optional[str] = Field(default=None, max_length=500)
    project_name: Optional[str] = Field(default=None, max_length=100)


class GitHubConnectionStatusResponse(BaseModel):
    connected: bool
    github_user_id: Optional[int] = None
    github_login: Optional[str] = None
    github_name: Optional[str] = None
    github_avatar_url: Optional[str] = None
    granted_scopes: List[str] = []
    private_repo_access: bool = False
    last_synced_at: Optional[datetime] = None
    repository_count: int = 0


class GitHubRepositoryResponse(BaseModel):
    id: UUID
    github_repository_id: int
    github_owner: str
    github_owner_avatar_url: Optional[str] = None
    repository_name: str
    full_name: str
    description: Optional[str] = None
    html_url: str
    clone_url: str
    default_branch: str
    language: Optional[str] = None
    visibility: str
    is_private: bool
    is_fork: bool
    relationship_type: str = "owner"
    stargazers_count: int
    forks_count: int
    pushed_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_synced_at: datetime
    already_imported: bool = False
    imported_project_id: Optional[UUID] = None

    model_config = {"from_attributes": True}


class GitHubSyncResponse(BaseModel):
    connection: GitHubConnectionStatusResponse
    repositories: List[GitHubRepositoryResponse]
    total_count: int
    public_count: int
    private_count: int


class GitHubImportResponse(BaseModel):
    project: ProjectResponse
    imported_files_count: int
    skipped_files_count: int


class GitHubImportProgressResponse(BaseModel):
    job_id: str
    repository_id: str
    status: str  # running | completed | failed
    stage: str
    step_index: int
    total_steps: int
    message: str
    total_files: int = 0
    processed_files: int = 0
    imported_files_count: int = 0
    skipped_files_count: int = 0
    error: Optional[str] = None
    result: Optional[GitHubImportResponse] = None
