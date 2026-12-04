"""
FastAPI endpoints for GitHub OAuth repository synchronization, status, and selective import.
"""
from typing import List, Optional
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.database import get_db
from app.integrations.github_service import (
    disconnect_github_account,
    get_github_connection_status,
    get_github_import_job,
    import_github_repository,
    list_user_github_repositories,
    start_github_import_job,
    sync_user_github_repositories,
)
from app.models.user import User
from app.schemas.github import (
    GitHubConnectionStatusResponse,
    GitHubImportProgressResponse,
    GitHubImportRequest,
    GitHubImportResponse,
    GitHubRepositoryResponse,
    GitHubSyncRequest,
    GitHubSyncResponse,
)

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
