"""
GitHub Integration Service:
- Verifies authenticated GitHub identity via GET https://api.github.com/user
- Paginates through ALL repositories via GET https://api.github.com/user/repos (per_page=100)
- Never logs or persists GitHub provider access tokens in PostgreSQL or files
- Supports selective import of repository default-branch source files into CodeSync projects
"""
import asyncio
import base64
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.projects import _serialize_project
from app.models.file import (
    FileSnapshot,
    ProjectFile,
    compute_sha256,
    filename_from_path,
)
from app.models.github import GitHubConnection, GitHubRepository
from app.models.project import Project
from app.models.revision import SourceRevisionEvent
from app.models.user import MemberRole, ProjectMember, User
from app.schemas.github import (
    GitHubConnectionStatusResponse,
    GitHubImportResponse,
    GitHubRepositoryResponse,
    GitHubSyncResponse,
)

logger = logging.getLogger("codesync.integrations.github")

GITHUB_API_BASE = "https://api.github.com"
MAX_IMPORT_FILES = 250
MAX_IMPORT_FILE_BYTES = 512 * 1024

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".svgz",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar", ".woff", ".woff2",
    ".ttf", ".eot", ".mp3", ".mp4", ".wav", ".avi", ".mov", ".exe",
    ".dll", ".so", ".dylib", ".bin", ".pyc", ".class", ".jar", ".o",
}


def _github_headers(token: Optional[str]) -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "CodeSync-Workspace/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def _parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _raise_for_github_error(resp: httpx.Response, context: str) -> None:
    if resp.status_code < 400:
        return

    remaining = resp.headers.get("X-RateLimit-Remaining")
    if resp.status_code == 429 or (resp.status_code == 403 and remaining == "0"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="GitHub API rate limit reached. Please wait briefly or reconnect your GitHub session.",
        )
    if resp.status_code == 401:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authorization token is invalid or expired. Please reconnect your GitHub account.",
        )
    if resp.status_code == 403:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"GitHub denied permission during {context}. "
                "If accessing a private repository, please grant private repository authorization."
            ),
        )
    if resp.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"GitHub resource not found while {context}.",
        )
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"GitHub API request failed during {context} (HTTP {resp.status_code}).",
    )


def _infer_file_language(path: str) -> str:
    lower = path.lower()
    ext_map = {
        ".py": "python",
        ".js": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".java": "java",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".c": "c",
        ".h": "c",
        ".go": "go",
        ".rs": "rust",
        ".json": "json",
        ".md": "markdown",
        ".css": "css",
        ".html": "html",
        ".yml": "yaml",
        ".yaml": "yaml",
        ".sql": "sql",
        ".sh": "shell",
    }
    for ext, lang in ext_map.items():
        if lower.endswith(ext):
            return lang
    return "plaintext"


def _is_safe_repo_file_path(path: str) -> bool:
    if not path or "\x00" in path or path.startswith("/") or path.startswith("\\"):
        return False
    norm = path.replace("\\", "/")
    parts = norm.split("/")
    if any(part in ("", ".", "..", ".git") for part in parts):
        return False
    lower = norm.lower()
    return not any(lower.endswith(ext) for ext in BINARY_EXTENSIONS)


def _has_next_page(resp: httpx.Response, batch_len: int, per_page: int = 100) -> bool:
    link = resp.headers.get("Link") or resp.headers.get("link") or ""
    if 'rel="next"' in link:
        return True
    if link:
        return False
    return batch_len >= per_page


async def verify_github_user(
    client: httpx.AsyncClient,
    provider_token: str,
) -> Tuple[Dict[str, Any], List[str], bool]:
    """Verify token authenticity against GitHub's /user endpoint and parse granted scopes."""
    resp = await client.get(
        f"{GITHUB_API_BASE}/user",
        headers=_github_headers(provider_token),
    )
    _raise_for_github_error(resp, "verifying GitHub account")
    gh_user = resp.json()

    header_names = {k.lower() for k in resp.headers.keys()}
    scopes_raw = resp.headers.get("X-OAuth-Scopes") or resp.headers.get("x-oauth-scopes") or ""
    scopes = [s.strip() for s in scopes_raw.split(",") if s.strip()]
    # GitHub OAuth `repo` grants private repo access; fine-grained/App tokens omit X-OAuth-Scopes entirely
    private_repo_access = ("repo" in scopes) or ("x-oauth-scopes" not in header_names)
    return gh_user, scopes, private_repo_access


async def fetch_all_repositories(
    client: httpx.AsyncClient,
    provider_token: str,
    verified_login: str,
    private_repo_access: bool,
) -> List[Dict[str, Any]]:
    """Fetch ALL pages of repositories from GET https://api.github.com/user/repos."""
    all_repos: List[Dict[str, Any]] = []
    seen_ids: set[int] = set()
    page = 1
    visibility = "all" if private_repo_access else "public"

    while True:
        resp = await client.get(
            f"{GITHUB_API_BASE}/user/repos",
            headers=_github_headers(provider_token),
            params={
                "per_page": 100,
                "page": page,
                "sort": "updated",
                "direction": "desc",
                "affiliation": "owner,collaborator,organization_member",
                "visibility": visibility,
            },
        )
        _raise_for_github_error(resp, "fetching GitHub repositories")
        batch = resp.json()
        if not isinstance(batch, list) or not batch:
            break

        for item in batch:
            repo_id = item.get("id")
            if repo_id is None or repo_id in seen_ids:
                continue
            seen_ids.add(repo_id)

            is_priv = bool(item.get("private", False))
            if is_priv and not private_repo_access:
                continue

            owner_obj = item.get("owner") or {}
            owner_login = owner_obj.get("login") or ""
            if owner_login.lower() == verified_login.lower():
                rel_type = "owner"
            elif owner_obj.get("type") == "Organization":
                rel_type = "organization_member"
            else:
                rel_type = "collaborator"

            item["_relationship_type"] = rel_type
            all_repos.append(item)

        if not _has_next_page(resp, len(batch), per_page=100):
            break
        page += 1

    return all_repos


async def _imported_project_map(
    user_id: UUID,
    db: AsyncSession,
) -> Dict[int, UUID]:
    res = await db.execute(
        select(Project.github_repository_id, Project.id).where(
            Project.owner_id == user_id,
            Project.github_repository_id.isnot(None),
        )
    )
    return {int(row[0]): row[1] for row in res.all() if row[0] is not None}


def _serialize_repo(
    repo: GitHubRepository,
    imported_map: Dict[int, UUID],
) -> GitHubRepositoryResponse:
    imported_pid = imported_map.get(repo.github_repository_id)
    return GitHubRepositoryResponse(
        id=repo.id,
        github_repository_id=repo.github_repository_id,
        github_owner=repo.github_owner,
        github_owner_avatar_url=repo.github_owner_avatar_url,
        repository_name=repo.repository_name,
        full_name=repo.full_name,
        description=repo.description,
        html_url=repo.html_url,
        clone_url=repo.clone_url,
        default_branch=repo.default_branch,
        language=repo.language,
        visibility=repo.visibility,
        is_private=repo.is_private,
        is_fork=repo.is_fork,
        relationship_type=repo.relationship_type,
        stargazers_count=repo.stargazers_count,
        forks_count=repo.forks_count,
        pushed_at=repo.pushed_at,
        updated_at=repo.updated_at,
        last_synced_at=repo.last_synced_at,
        already_imported=imported_pid is not None,
        imported_project_id=imported_pid,
    )


def _serialize_connection(
    conn: Optional[GitHubConnection],
    repo_count: int,
) -> GitHubConnectionStatusResponse:
    if not conn or conn.disconnected_at is not None:
        return GitHubConnectionStatusResponse(
            connected=False,
            repository_count=0,
        )
    scopes = [s for s in (conn.granted_scopes or "").split(",") if s]
    return GitHubConnectionStatusResponse(
        connected=True,
        github_user_id=conn.github_user_id,
        github_login=conn.github_login,
        github_name=conn.github_name,
        github_avatar_url=conn.github_avatar_url,
        granted_scopes=scopes,
        private_repo_access=conn.private_repo_access,
        last_synced_at=conn.last_synced_at,
        repository_count=repo_count,
    )


async def sync_user_github_repositories(
    current_user: User,
    provider_token: str,
    db: AsyncSession,
) -> GitHubSyncResponse:
    """Verify GitHub identity via /user, paginate all /user/repos, and persist metadata cleanly."""
    clean_token = (provider_token or "").strip()
    if not clean_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing GitHub provider access token.",
        )

    async with httpx.AsyncClient(timeout=20.0) as client:
        gh_user, scopes, private_repo_access = await verify_github_user(client, clean_token)
        gh_login = gh_user.get("login")
        gh_uid = gh_user.get("id")
        if not gh_login or gh_uid is None:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="GitHub /user response missing verified account identity.",
            )

        raw_repos = await fetch_all_repositories(
            client=client,
            provider_token=clean_token,
            verified_login=gh_login,
            private_repo_access=private_repo_access,
        )

    now = datetime.now(timezone.utc)
    conn_res = await db.execute(
        select(GitHubConnection).where(
            GitHubConnection.supabase_user_id == current_user.supabase_user_id
        )
    )
    conn = conn_res.scalar_one_or_none()
    scopes_csv = ",".join(scopes)
    if not conn:
        conn = GitHubConnection(
            supabase_user_id=current_user.supabase_user_id,
            github_user_id=int(gh_uid),
            github_login=gh_login,
            github_name=gh_user.get("name"),
            github_avatar_url=gh_user.get("avatar_url"),
            granted_scopes=scopes_csv,
            private_repo_access=private_repo_access,
            last_synced_at=now,
            disconnected_at=None,
        )
        db.add(conn)
    else:
        conn.github_user_id = int(gh_uid)
        conn.github_login = gh_login
        conn.github_name = gh_user.get("name")
        conn.github_avatar_url = gh_user.get("avatar_url")
        conn.granted_scopes = scopes_csv
        conn.private_repo_access = private_repo_access
        conn.last_synced_at = now
        conn.disconnected_at = None

    existing_res = await db.execute(
        select(GitHubRepository).where(
            GitHubRepository.supabase_user_id == current_user.supabase_user_id
        )
    )
    existing_by_gh_id = {r.github_repository_id: r for r in existing_res.scalars().all()}
    fetched_ids: set[int] = set()

    for raw in raw_repos:
        gh_repo_id = int(raw["id"])
        fetched_ids.add(gh_repo_id)
        owner_obj = raw.get("owner") or {}
        is_private = bool(raw.get("private", False))
        visibility = raw.get("visibility") or ("private" if is_private else "public")

        record = existing_by_gh_id.get(gh_repo_id)
        if not record:
            record = GitHubRepository(
                supabase_user_id=current_user.supabase_user_id,
                github_repository_id=gh_repo_id,
            )
            db.add(record)

        record.github_owner = owner_obj.get("login") or gh_login
        record.github_owner_avatar_url = owner_obj.get("avatar_url")
        record.repository_name = raw.get("name") or ""
        record.full_name = raw.get("full_name") or f"{record.github_owner}/{record.repository_name}"
        record.description = raw.get("description")
        record.html_url = raw.get("html_url") or ""
        record.clone_url = raw.get("clone_url") or ""
        record.default_branch = raw.get("default_branch") or "main"
        record.language = raw.get("language")
        record.visibility = visibility
        record.is_private = is_private
        record.is_fork = bool(raw.get("fork", False))
        record.relationship_type = raw.get("_relationship_type") or "owner"
        record.stargazers_count = int(raw.get("stargazers_count") or 0)
        record.forks_count = int(raw.get("forks_count") or 0)
        record.pushed_at = _parse_iso_datetime(raw.get("pushed_at"))
        record.updated_at = _parse_iso_datetime(raw.get("updated_at"))
        record.last_synced_at = now

    for old_id, old_row in existing_by_gh_id.items():
        if old_id not in fetched_ids:
            await db.delete(old_row)

    await db.commit()
    logger.info("Synchronized %d GitHub repositories for user %s", len(fetched_ids), current_user.supabase_user_id)

    repos_out = await list_user_github_repositories(current_user=current_user, db=db)
    public_count = sum(1 for r in repos_out if not r.is_private)
    private_count = sum(1 for r in repos_out if r.is_private)

    return GitHubSyncResponse(
        connection=_serialize_connection(conn, len(repos_out)),
        repositories=repos_out,
        total_count=len(repos_out),
        public_count=public_count,
        private_count=private_count,
    )


async def list_user_github_repositories(
    current_user: User,
    db: AsyncSession,
    visibility_filter: Optional[str] = None,
    language_filter: Optional[str] = None,
    relationship_filter: Optional[str] = None,
    search_query: Optional[str] = None,
    sort_by: str = "updated",
) -> List[GitHubRepositoryResponse]:
    """Return ONLY synchronized GitHub repositories belonging to the verified Supabase user."""
    query = select(GitHubRepository).where(
        GitHubRepository.supabase_user_id == current_user.supabase_user_id
    )

    if visibility_filter == "public":
        query = query.where(GitHubRepository.is_private.is_(False))
    elif visibility_filter == "private":
        query = query.where(GitHubRepository.is_private.is_(True))

    if language_filter and language_filter.lower() != "all":
        query = query.where(func.lower(GitHubRepository.language) == language_filter.strip().lower())

    if relationship_filter and relationship_filter != "all":
        query = query.where(GitHubRepository.relationship_type == relationship_filter)

    if sort_by == "name":
        query = query.order_by(func.lower(GitHubRepository.repository_name).asc())
    else:
        query = query.order_by(
            GitHubRepository.pushed_at.desc().nullslast(),
            GitHubRepository.updated_at.desc().nullslast(),
        )

    res = await db.execute(query)
    repos = res.scalars().all()

    if search_query and search_query.strip():
        q = search_query.strip().lower()
        repos = [
            r
            for r in repos
            if q in r.repository_name.lower()
            or q in r.full_name.lower()
            or q in (r.description or "").lower()
            or q in (r.language or "").lower()
        ]

    imported_map = await _imported_project_map(current_user.id, db)
    return [_serialize_repo(r, imported_map) for r in repos]


async def get_github_connection_status(
    current_user: User,
    db: AsyncSession,
) -> GitHubConnectionStatusResponse:
    conn_res = await db.execute(
        select(GitHubConnection).where(
            GitHubConnection.supabase_user_id == current_user.supabase_user_id
        )
    )
    conn = conn_res.scalar_one_or_none()
    count_res = await db.execute(
        select(func.count(GitHubRepository.id)).where(
            GitHubRepository.supabase_user_id == current_user.supabase_user_id
        )
    )
    repo_count = int(count_res.scalar() or 0)
    return _serialize_connection(conn, repo_count)


async def disconnect_github_account(
    current_user: User,
    db: AsyncSession,
) -> GitHubConnectionStatusResponse:
    """
    Safely disconnect GitHub account and clear synchronized GitHub repository metadata.
    NEVER deletes user CodeSync projects or imported source files.
    """
    await db.execute(
        delete(GitHubRepository).where(
            GitHubRepository.supabase_user_id == current_user.supabase_user_id
        )
    )
    await db.execute(
        delete(GitHubConnection).where(
            GitHubConnection.supabase_user_id == current_user.supabase_user_id
        )
    )
    await db.commit()
    return GitHubConnectionStatusResponse(connected=False, repository_count=0)


async def import_github_repository(
    repository_id: str,
    current_user: User,
    db: AsyncSession,
    provider_token: Optional[str] = None,
    custom_project_name: Optional[str] = None,
) -> GitHubImportResponse:
    """
    Import a synchronized GitHub repository's default branch source files into a CodeSync project.
    Prevents duplicate imports per user & GitHub repository ID.
    """
    gh_repo: Optional[GitHubRepository] = None
    try:
        repo_uuid = UUID(repository_id)
        res = await db.execute(
            select(GitHubRepository).where(
                GitHubRepository.id == repo_uuid,
                GitHubRepository.supabase_user_id == current_user.supabase_user_id,
            )
        )
        gh_repo = res.scalar_one_or_none()
    except ValueError:
        if repository_id.isdigit():
            res = await db.execute(
                select(GitHubRepository).where(
                    GitHubRepository.github_repository_id == int(repository_id),
                    GitHubRepository.supabase_user_id == current_user.supabase_user_id,
                )
            )
            gh_repo = res.scalar_one_or_none()

    if not gh_repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub repository not found in your synchronized repositories.",
        )

    # Duplicate import check
    dup_res = await db.execute(
        select(Project).where(
            Project.owner_id == current_user.id,
            Project.github_repository_id == gh_repo.github_repository_id,
        )
    )
    existing = dup_res.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Already imported into CodeSync.",
                "existing_project_id": str(existing.id),
                "project_name": existing.name,
            },
        )

    clean_token = (provider_token or "").strip() or None
    if gh_repo.is_private and not clean_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "A live GitHub authorization token with private repository access is required "
                "to import private repositories. Please reconnect GitHub."
            ),
        )

    headers = _github_headers(clean_token)
    branch = gh_repo.default_branch or "main"
    imported_commit_sha = ""
    imported_files: List[Tuple[str, str, str]] = []
    skipped_count = 0

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Verify token/access against GitHub repository endpoint
        repo_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}",
            headers=headers,
        )
        _raise_for_github_error(repo_resp, f"verifying access to {gh_repo.full_name}")

        commit_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/commits/{branch}",
            headers=headers,
        )
        if commit_resp.status_code in (404, 409):
            # Empty repository with no commits yet
            imported_commit_sha = "empty"
            tree_items: List[Dict[str, Any]] = []
        else:
            _raise_for_github_error(commit_resp, f"reading commit on branch {branch}")
            commit_data = commit_resp.json()
            imported_commit_sha = commit_data.get("sha") or ""
            tree_sha = (
                ((commit_data.get("commit") or {}).get("tree") or {}).get("sha")
                or imported_commit_sha
            )
            tree_resp = await client.get(
                f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/git/trees/{tree_sha}",
                headers=headers,
                params={"recursive": "1"},
            )
            _raise_for_github_error(tree_resp, f"listing files for {gh_repo.full_name}")
            tree_items = tree_resp.json().get("tree") or []

        candidate_blobs: List[Tuple[str, str]] = []
        for entry in tree_items:
            if entry.get("type") != "blob":
                continue
            path = str(entry.get("path") or "")
            size = int(entry.get("size") or 0)
            sha = str(entry.get("sha") or "")
            if not sha or not _is_safe_repo_file_path(path) or size > MAX_IMPORT_FILE_BYTES:
                skipped_count += 1
                continue
            if len(candidate_blobs) >= MAX_IMPORT_FILES:
                skipped_count += 1
                continue
            candidate_blobs.append((path, sha))

        sem = asyncio.Semaphore(8)

        async def _fetch_blob(path: str, sha: str) -> Optional[Tuple[str, str, str]]:
            async with sem:
                blob_resp = await client.get(
                    f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/git/blobs/{sha}",
                    headers=headers,
                )
                if blob_resp.status_code >= 400:
                    return None
                payload = blob_resp.json()
                encoding = payload.get("encoding")
                raw_content = payload.get("content") or ""
                if encoding == "base64":
                    try:
                        decoded_bytes = base64.b64decode(raw_content)
                        if b"\x00" in decoded_bytes:
                            return None
                        text = decoded_bytes.decode("utf-8")
                    except (ValueError, UnicodeDecodeError):
                        return None
                else:
                    text = str(raw_content)
                return path, _infer_file_language(path), text

        blob_results = await asyncio.gather(
            *[_fetch_blob(path, sha) for path, sha in candidate_blobs]
        )
        for item in blob_results:
            if item is None:
                skipped_count += 1
            else:
                imported_files.append(item)

    if not imported_files:
        imported_files.append(
            (
                "README.md",
                "markdown",
                f"# {gh_repo.full_name}\n\nImported from GitHub ({branch}).\n",
            )
        )

    base_name = (custom_project_name or gh_repo.repository_name).strip()[:100]
    project_name = base_name
    suffix = 1
    while True:
        name_check = await db.execute(
            select(Project.id).where(
                Project.owner_id == current_user.id,
                Project.name == project_name,
            )
        )
        if not name_check.scalar_one_or_none():
            break
        suffix += 1
        project_name = f"{base_name[:90]}-{suffix}"

    project = Project(
        name=project_name,
        description=gh_repo.description or f"Imported from GitHub repository {gh_repo.full_name}",
        icon="folder",
        owner_id=current_user.id,
        visibility="private",
        programming_language=gh_repo.language or "JavaScript",
        template="GitHub Import",
        status="active",
        current_revision=1,
        source_type="github",
        github_repository_id=gh_repo.github_repository_id,
        github_full_name=gh_repo.full_name,
        imported_commit_sha=imported_commit_sha or None,
    )
    db.add(project)
    await db.flush()

    db.add(
        ProjectMember(
            project_id=project.id,
            user_id=current_user.id,
            role=MemberRole.OWNER,
        )
    )

    for path, lang, content in imported_files:
        content_hash = compute_sha256(content)
        pf = ProjectFile(
            project_id=project.id,
            name=filename_from_path(path),
            path=path,
            language=lang,
            content=content,
            content_hash=content_hash,
            revision=1,
            updated_by=current_user.id,
            last_modified_by=current_user.id,
        )
        db.add(pf)
        await db.flush()
        db.add(
            FileSnapshot(
                file_id=pf.id,
                revision=1,
                text_content=content,
                version_hash=content_hash,
            )
        )
        db.add(
            SourceRevisionEvent(
                project_id=project.id,
                file_id=pf.id,
                revision=1,
                updated_by=current_user.id,
                previous_content="",
                new_content=content,
                change_summary=f"Imported {path} from {gh_repo.full_name}",
            )
        )

    await db.commit()
    await db.refresh(project)

    serialized = await _serialize_project(project, db, current_user.id)
    return GitHubImportResponse(
        project=serialized,
        imported_files_count=len(imported_files),
        skipped_files_count=skipped_count,
    )
