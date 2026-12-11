"""
FastAPI endpoints for GitHub OAuth repository synchronization, status, and selective import.
"""
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routes.projects import _serialize_project
from app.core.config import settings
from app.db.database import get_db
from app.integrations.github_git_service import (
    checkout_branch,
    commit_git_changes,
    create_branch,
    fetch_git_remote,
    get_git_diff,
    get_git_status,
    list_local_branches,
    pull_git_changes,
    push_git_changes,
    stage_git_paths,
    unstage_git_paths,
)
from app.integrations.github_service import (
    create_github_oauth_authorize_url,
    disconnect_github_account,
    get_github_connection_status,
    get_github_import_job,
    handle_github_oauth_callback,
    import_github_repository,
    link_project_to_github_repo,
    list_repository_branches,
    list_user_github_repositories,
    start_github_import_job,
    sync_user_github_repositories,
    unlink_project_github_repo,
)
from app.models.user import User
from app.schemas.github import (
    GitBranchCreateRequest,
    GitCheckoutRequest,
    GitCommitRequest,
    GitCommitResponse,
    GitDiffResponse,
    GitHubBranchResponse,
    GitHubConnectionStatusResponse,
    GitHubImportProgressResponse,
    GitHubImportRequest,
    GitHubImportResponse,
    GitHubLinkProjectRequest,
    GitHubOAuthAuthorizeResponse,
    GitHubRepositoryResponse,
    GitHubSyncRequest,
    GitHubSyncResponse,
    GitPathsRequest,
    GitPullResponse,
    GitPushResponse,
    GitStatusResponse,
)
from app.schemas.project import ProjectResponse

router = APIRouter(prefix="/integrations/github", tags=["GitHub Integration"])


def _require_https_for_tokens_in_production(request: Request) -> None:
    """Enforce HTTPS transport for GitHub provider tokens outside local development."""
    if settings.EXECUTION_MODE.lower() != "production":
        return
    host = (request.headers.get("host") or "").split(":")[0].lower()
    if host in ("localhost", "127.0.0.1", "test"):
        return
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    if proto != "https":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="HTTPS is required when transmitting GitHub provider tokens in production.",
        )


@router.post("/sync", response_model=GitHubSyncResponse)
async def sync_github(
    request: Request,
    payload: GitHubSyncRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Verify the transient GitHub provider token via /user, paginate all /user/repos, and store metadata."""
    _require_https_for_tokens_in_production(request)
    return await sync_user_github_repositories(
        current_user=current_user,
        provider_token=payload.provider_token,
        db=db,
    )


@router.post("/refresh", response_model=GitHubSyncResponse)
async def refresh_github(
    request: Request,
    payload: GitHubSyncRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Securely refresh GitHub repositories using an active, verified GitHub provider token."""
    _require_https_for_tokens_in_production(request)
    return await sync_user_github_repositories(
        current_user=current_user,
        provider_token=payload.provider_token,
        db=db,
    )


@router.get("/repositories", response_model=List[GitHubRepositoryResponse])
async def get_github_repositories(
    visibility: Optional[str] = Query(default=None, description="public | private | all"),
    language: Optional[str] = Query(default=None),
    relationship: Optional[str] = Query(default=None, description="owner | collaborator | organization_member | all"),
    q: Optional[str] = Query(default=None),
    sort: str = Query(default="updated", description="updated | name"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List synchronized GitHub repositories strictly belonging to the authenticated user."""
    return await list_user_github_repositories(
        current_user=current_user,
        db=db,
        visibility_filter=visibility,
        language_filter=language,
        relationship_filter=relationship,
        search_query=q,
        sort_by=sort,
    )


@router.post(
    "/repositories/{repository_id}/import",
    response_model=GitHubImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_repository(
    repository_id: str,
    request: Request,
    payload: Optional[GitHubImportRequest] = Body(default=None),
    x_github_token: Optional[str] = Header(default=None, alias="X-GitHub-Token"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Selectively import a single GitHub repository's default branch into CodeSync."""
    token = (payload.provider_token if payload else None) or x_github_token
    if token:
        _require_https_for_tokens_in_production(request)
    return await import_github_repository(
        repository_id=repository_id,
        current_user=current_user,
        db=db,
        provider_token=token,
        custom_project_name=payload.project_name if payload else None,
    )


@router.post(
    "/repositories/{repository_id}/import/start",
    response_model=GitHubImportProgressResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_import_repository_job(
    repository_id: str,
    request: Request,
    payload: Optional[GitHubImportRequest] = Body(default=None),
    x_github_token: Optional[str] = Header(default=None, alias="X-GitHub-Token"),
    current_user: User = Depends(get_current_user),
):
    """Start a tracked background GitHub repository import job returning real progress."""
    token = (payload.provider_token if payload else None) or x_github_token
    if token:
        _require_https_for_tokens_in_production(request)
    return await start_github_import_job(
        repository_id=repository_id,
        current_user=current_user,
        provider_token=token,
        custom_project_name=payload.project_name if payload else None,
    )


@router.get("/imports/{job_id}", response_model=GitHubImportProgressResponse)
async def fetch_import_progress(
    job_id: str,
    current_user: User = Depends(get_current_user),
):
    """Fetch live progress stages and counts for a GitHub import job."""
    return get_github_import_job(job_id=job_id, current_user=current_user)


@router.get("/status", response_model=GitHubConnectionStatusResponse)
async def github_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return whether GitHub is connected for the current user and latest sync timestamp."""
    return await get_github_connection_status(current_user=current_user, db=db)


@router.delete("/connection", response_model=GitHubConnectionStatusResponse)
async def delete_github_connection(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Safely disconnect GitHub while preserving all CodeSync projects and imported files."""
    return await disconnect_github_account(current_user=current_user, db=db)


@router.get("/oauth/authorize", response_model=GitHubOAuthAuthorizeResponse)
async def github_oauth_authorize(
    include_private: bool = Query(default=False),
    redirect_to: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate a single-use CSRF-protected GitHub OAuth authorization URL."""
    return await create_github_oauth_authorize_url(
        current_user=current_user,
        include_private=include_private,
        db=db,
        redirect_to=redirect_to,
    )


@router.get("/oauth/callback")
async def github_oauth_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Handle GitHub OAuth callback, encrypt token at rest, and redirect to Settings."""
    if error:
        target = f"{settings.effective_frontend_url}/settings?tab=integrations&github_error={error}"
        return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)
    redirect_url = await handle_github_oauth_callback(code=code or "", state=state or "", db=db)
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)


@router.get("/repositories/{owner}/{repo}/branches", response_model=List[GitHubBranchResponse])
async def get_repo_branches(
    owner: str,
    repo: str,
    x_github_token: Optional[str] = Header(default=None, alias="X-GitHub-Token"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List branches for a repository accessible to the authenticated GitHub user."""
    return await list_repository_branches(
        current_user=current_user,
        owner=owner,
        repo=repo,
        db=db,
        provider_token=x_github_token,
    )


@router.post("/projects/{project_id}/link", response_model=ProjectResponse)
async def link_project_repository(
    project_id: UUID,
    payload: GitHubLinkProjectRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Link an existing CodeSync project to a GitHub repository and branch."""
    project = await link_project_to_github_repo(
        project_id=project_id,
        repository_id=payload.repository_id,
        branch=payload.branch,
        import_files=payload.import_files,
        current_user=current_user,
        db=db,
    )
    return await _serialize_project(project, db, current_user.id)


@router.post("/projects/{project_id}/unlink", response_model=ProjectResponse)
async def unlink_project_repository(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Disconnect a project from its linked GitHub repository (Owner-only)."""
    project = await unlink_project_github_repo(
        project_id=project_id,
        current_user=current_user,
        db=db,
    )
    return await _serialize_project(project, db, current_user.id)


@router.get("/projects/{project_id}/git/status", response_model=GitStatusResponse)
async def git_status(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_git_status(project_id=project_id, current_user=current_user, db=db)


@router.get("/projects/{project_id}/git/diff", response_model=GitDiffResponse)
async def git_diff(
    project_id: UUID,
    path: str = Query(..., min_length=1),
    staged: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_git_diff(project_id=project_id, path=path, staged=staged, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/stage", response_model=GitStatusResponse)
async def git_stage(
    project_id: UUID,
    payload: GitPathsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await stage_git_paths(project_id=project_id, paths=payload.paths, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/unstage", response_model=GitStatusResponse)
async def git_unstage(
    project_id: UUID,
    payload: GitPathsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await unstage_git_paths(project_id=project_id, paths=payload.paths, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/commit", response_model=GitCommitResponse)
async def git_commit(
    project_id: UUID,
    payload: GitCommitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await commit_git_changes(project_id=project_id, message=payload.message, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/push", response_model=GitPushResponse)
async def git_push(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await push_git_changes(project_id=project_id, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/pull", response_model=GitPullResponse)
async def git_pull(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await pull_git_changes(project_id=project_id, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/fetch", response_model=GitStatusResponse)
async def git_fetch(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await fetch_git_remote(project_id=project_id, current_user=current_user, db=db)


@router.get("/projects/{project_id}/git/branches", response_model=List[GitHubBranchResponse])
async def git_list_branches(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_local_branches(project_id=project_id, current_user=current_user, db=db)


@router.post("/projects/{project_id}/git/branches", response_model=List[GitHubBranchResponse])
async def git_create_branch(
    project_id: UUID,
    payload: GitBranchCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await create_branch(
        project_id=project_id,
        name=payload.name,
        checkout=payload.checkout,
        current_user=current_user,
        db=db,
    )


@router.post("/projects/{project_id}/git/checkout", response_model=GitStatusResponse)
async def git_checkout(
    project_id: UUID,
    payload: GitCheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await checkout_branch(project_id=project_id, branch=payload.branch, current_user=current_user, db=db)
