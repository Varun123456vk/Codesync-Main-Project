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


class GitHubOAuthAuthorizeResponse(BaseModel):
    authorize_url: str
    configured: bool = True


class GitHubBranchResponse(BaseModel):
    name: str
    is_default: bool = False
    protected: bool = False
    commit_sha: Optional[str] = None


class GitHubLinkProjectRequest(BaseModel):
    repository_id: str
    branch: Optional[str] = Field(default=None, max_length=120)
    import_files: bool = False


class GitStatusFile(BaseModel):
    path: str
    status: str  # modified | added | deleted | renamed | untracked | conflicted
    staged: bool = False


class GitCollaboratorWarning(BaseModel):
    user_id: str
    name: str
    active_file: str = ""


class GitStatusResponse(BaseModel):
    linked: bool
    repository_full_name: Optional[str] = None
    branch: Optional[str] = None
    ahead: int = 0
    behind: int = 0
    has_conflicts: bool = False
    files: List[GitStatusFile] = []
    active_collaborators: List[GitCollaboratorWarning] = []
    recent_contributors: List[str] = []
    warning: Optional[str] = None


class GitDiffResponse(BaseModel):
    path: str
    staged: bool = False
    diff: str = ""


class GitPathsRequest(BaseModel):
    paths: List[str] = Field(default_factory=list)


class GitCommitRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


class GitCommitResponse(BaseModel):
    commit_sha: str
    message: str
    author_name: str
    author_email: str
    committed_files_count: int = 0


class GitPushResponse(BaseModel):
    pushed: bool
    branch: str
    remote: str = "origin"
    summary: str
    rejected_reason: Optional[str] = None


class GitPullResponse(BaseModel):
    pulled: bool
    branch: str
    summary: str
    updated_files_count: int = 0
    has_conflicts: bool = False
    conflict_files: List[str] = []


class GitBranchCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    checkout: bool = True


class GitCheckoutRequest(BaseModel):
    branch: str = Field(..., min_length=1, max_length=120)
