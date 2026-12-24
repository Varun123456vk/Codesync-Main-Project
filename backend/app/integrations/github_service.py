"""
GitHub Integration Service:
- Verifies authenticated GitHub identity via GET https://api.github.com/user
- Paginates through ALL repositories via GET https://api.github.com/user/repos (per_page=100)
- Never logs or persists GitHub provider access tokens in PostgreSQL or files
- Supports selective import of repository default-branch source files into CodeSync projects
"""
import asyncio
import base64
import hashlib
import io
import logging
import secrets
import uuid as uuid_mod
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.projects import _serialize_project
from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.integrations.email.encryption import decrypt_token, encrypt_token
from app.models.file import (
    FileSnapshot,
    ProjectFile,
    compute_sha256,
    filename_from_path,
    parent_dir_from_path,
)
from app.models.github import GitHubConnection, GitHubOAuthState, GitHubRepository
from app.models.project import Project
from app.models.revision import SourceRevisionEvent
from app.models.user import MemberRole, ProjectMember, User
from app.schemas.github import (
    GitHubBranchResponse,
    GitHubConnectionStatusResponse,
    GitHubImportProgressResponse,
    GitHubImportResponse,
    GitHubOAuthAuthorizeResponse,
    GitHubRepositoryResponse,
    GitHubSyncResponse,
)
from app.services.project_storage import (
    cleanup_project_storage,
    compute_bytes_sha256,
    guess_mime_type,
    save_binary_asset,
    sync_project_workspace,
)
from app.services.workspace_events import record_activity

logger = logging.getLogger("codesync.integrations.github")

GITHUB_API_BASE = "https://api.github.com"
MAX_IMPORT_FILES = 1000
MAX_IMPORT_FILE_BYTES = 2 * 1024 * 1024  # 2 MB for text/config/lockfiles
MAX_IMPORT_ASSET_BYTES = 4 * 1024 * 1024  # 4 MB for binary image/font/PDF assets

SUPPORTED_BINARY_ASSET_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".avif",
    ".pdf", ".woff", ".woff2", ".ttf", ".otf", ".eot",
}

BLOCKED_BINARY_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bin", ".pyc", ".class", ".jar",
    ".o", ".a", ".lib", ".zip", ".tar", ".gz", ".7z", ".rar",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".mkv",
}


@dataclass
class ImportJobState:
    job_id: str
    user_id: str
    repository_id: str
    status: str = "running"
    stage: str = "connecting"
    step_index: int = 1
    total_steps: int = 6
    message: str = "Connecting to GitHub..."
    total_files: int = 0
    processed_files: int = 0
    imported_files_count: int = 0
    skipped_files_count: int = 0
    error: Optional[str] = None
    result: Optional[GitHubImportResponse] = None


_import_jobs: Dict[str, ImportJobState] = {}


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
        ".mdx": "markdown",
        ".css": "css",
        ".scss": "scss",
        ".html": "html",
        ".htm": "html",
        ".svg": "xml",
        ".xml": "xml",
        ".yml": "yaml",
        ".yaml": "yaml",
        ".toml": "ini",
        ".sql": "sql",
        ".sh": "shell",
    }
    for ext, lang in ext_map.items():
        if lower.endswith(ext):
            return lang
    return "plaintext"


def _is_supported_binary_asset(path: str) -> bool:
    lower = path.lower()
    return any(lower.endswith(ext) for ext in SUPPORTED_BINARY_ASSET_EXTENSIONS)


def _is_safe_repo_file_path(path: str) -> bool:
    if not path or "\x00" in path or path.startswith("/") or path.startswith("\\"):
        return False
    norm = path.replace("\\", "/")
    parts = norm.split("/")
    if any(part in ("", ".", "..", ".git", "node_modules") for part in parts):
        return False
    lower = norm.lower()
    return not any(lower.endswith(ext) for ext in BLOCKED_BINARY_EXTENSIONS)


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
    encrypted_tok = encrypt_token(clean_token)
    if not conn:
        conn = GitHubConnection(
            supabase_user_id=current_user.supabase_user_id,
            github_user_id=int(gh_uid),
            github_login=gh_login,
            github_name=gh_user.get("name"),
            github_avatar_url=gh_user.get("avatar_url"),
            granted_scopes=scopes_csv,
            private_repo_access=private_repo_access,
            encrypted_access_token=encrypted_tok,
            token_updated_at=now,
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
        conn.encrypted_access_token = encrypted_tok
        conn.token_updated_at = now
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


@dataclass
class _ExtractedEntry:
    path: str
    file_type: str  # text | binary | folder
    language: str
    text_content: str = ""
    raw_bytes: bytes = b""


def _classify_imported_bytes(path: str, raw_bytes: bytes) -> Optional[_ExtractedEntry]:
    is_asset = _is_supported_binary_asset(path)
    max_limit = MAX_IMPORT_ASSET_BYTES if is_asset else MAX_IMPORT_FILE_BYTES
    if len(raw_bytes) > max_limit:
        return None
    if not is_asset:
        try:
            if b"\x00" in raw_bytes:
                raise UnicodeDecodeError("utf-8", raw_bytes, 0, 1, "null byte")
            text = raw_bytes.decode("utf-8")
            return _ExtractedEntry(
                path=path,
                file_type="text",
                language=_infer_file_language(path),
                text_content=text,
                raw_bytes=raw_bytes,
            )
        except UnicodeDecodeError:
            return None
    return _ExtractedEntry(
        path=path,
        file_type="binary",
        language="binary",
        text_content="",
        raw_bytes=raw_bytes,
    )


def _extract_from_zipball(zip_bytes: bytes) -> Tuple[List[_ExtractedEntry], int]:
    entries: List[_ExtractedEntry] = []
    skipped = 0
    seen_paths: set[str] = set()
    dir_has_files: set[str] = set()
    empty_dirs: List[str] = []

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            raw_name = info.filename.replace("\\", "/")
            # Strip GitHub's single top-level `<owner>-<repo>-<sha>/` archive folder
            if "/" not in raw_name:
                continue
            rel = raw_name.split("/", 1)[1].strip("/")
            if not rel:
                continue
            if info.is_dir():
                if _is_safe_repo_file_path(f"{rel}/placeholder"):
                    empty_dirs.append(rel)
                continue
            if not _is_safe_repo_file_path(rel) or rel in seen_paths:
                skipped += 1
                continue
            if len(entries) >= MAX_IMPORT_FILES:
                skipped += 1
                continue

            raw_data = zf.read(info)
            classified = _classify_imported_bytes(rel, raw_data)
            if not classified:
                skipped += 1
                continue

            seen_paths.add(rel)
            parts = rel.split("/")
            for i in range(1, len(parts)):
                dir_has_files.add("/".join(parts[:i]))
            entries.append(classified)

    for d in empty_dirs:
        if d not in dir_has_files and d not in seen_paths and len(entries) < MAX_IMPORT_FILES:
            seen_paths.add(d)
            entries.append(_ExtractedEntry(path=d, file_type="folder", language="folder"))

    return entries, skipped


async def import_github_repository(
    repository_id: str,
    current_user: User,
    db: AsyncSession,
    provider_token: Optional[str] = None,
    custom_project_name: Optional[str] = None,
    progress_cb: Optional[Callable[[str, int, str, int, int], None]] = None,
) -> GitHubImportResponse:
    """
    Import a complete GitHub repository's default branch (all folders, nested files,
    hidden config files, docs, and supported binary assets) into a CodeSync project.
    """
    def _report(stage: str, step: int, msg: str, total: int = 0, processed: int = 0) -> None:
        if progress_cb:
            progress_cb(stage, step, msg, total, processed)

    _report("connecting", 1, "Connecting to GitHub...", 0, 0)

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
    extracted: List[_ExtractedEntry] = []
    skipped_count = 0

    async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
        _report("fetching_tree", 2, "Fetching repository structure...", 0, 0)
        repo_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}",
            headers=headers,
        )
        _raise_for_github_error(repo_resp, f"verifying access to {gh_repo.full_name}")
        repo_meta = repo_resp.json() if repo_resp.content else {}
        branch = str(repo_meta.get("default_branch") or branch or "main")

        commit_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/commits/{branch}",
            headers=headers,
        )
        tree_items: List[Dict[str, Any]] = []
        if commit_resp.status_code in (404, 409):
            imported_commit_sha = "empty"
        else:
            _raise_for_github_error(commit_resp, f"reading commit on branch {branch}")
            commit_data = commit_resp.json()
            imported_commit_sha = commit_data.get("sha") or ""
            tree_sha = (
                ((commit_data.get("commit") or {}).get("tree") or {}).get("sha")
                or imported_commit_sha
            )

            # Strategy 1 (preferred): Download single zip archive for complete recursive tree + assets without N+1 rate limits
            _report("downloading", 3, "Downloading files...", 0, 0)
            zip_resp = await client.get(
                f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/zipball/{branch}",
                headers=headers,
            )
            if zip_resp.status_code == 200 and zip_resp.content:
                try:
                    extracted, skipped_count = _extract_from_zipball(zip_resp.content)
                    _report("downloading", 3, f"Downloaded {len(extracted)} files...", len(extracted), len(extracted))
                except zipfile.BadZipFile:
                    extracted = []

            # Strategy 2 (fallback for non-zip responses / test mocks / partial endpoints): Recursive Git Trees + Blobs
            if not extracted:
                tree_resp = await client.get(
                    f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/git/trees/{tree_sha}",
                    headers=headers,
                    params={"recursive": "1"},
                )
                _raise_for_github_error(tree_resp, f"listing files for {gh_repo.full_name}")
                tree_payload = tree_resp.json()
                tree_items = tree_payload.get("tree") or []

                candidate_blobs: List[Tuple[str, str]] = []
                for entry in tree_items:
                    if entry.get("type") != "blob":
                        continue
                    path = str(entry.get("path") or "")
                    size = int(entry.get("size") or 0)
                    sha = str(entry.get("sha") or "")
                    max_sz = MAX_IMPORT_ASSET_BYTES if _is_supported_binary_asset(path) else MAX_IMPORT_FILE_BYTES
                    if not sha or not _is_safe_repo_file_path(path) or size > max_sz:
                        skipped_count += 1
                        continue
                    if len(candidate_blobs) >= MAX_IMPORT_FILES:
                        skipped_count += 1
                        continue
                    candidate_blobs.append((path, sha))

                total_cand = len(candidate_blobs)
                _report("downloading", 3, f"Downloading {total_cand} files...", total_cand, 0)
                sem = asyncio.Semaphore(8)
                processed_counter = 0

                async def _fetch_blob(path: str, sha: str) -> Optional[_ExtractedEntry]:
                    nonlocal processed_counter
                    async with sem:
                        blob_resp = await client.get(
                            f"{GITHUB_API_BASE}/repos/{gh_repo.full_name}/git/blobs/{sha}",
                            headers=headers,
                        )
                        if blob_resp.status_code in (401, 403, 429):
                            _raise_for_github_error(blob_resp, f"downloading {path}")
                        if blob_resp.status_code >= 400:
                            processed_counter += 1
                            return None
                        payload = blob_resp.json()
                        encoding = payload.get("encoding")
                        raw_content = payload.get("content") or ""
                        if encoding == "base64":
                            try:
                                decoded_bytes = base64.b64decode(raw_content)
                            except ValueError:
                                processed_counter += 1
                                return None
                        else:
                            decoded_bytes = str(raw_content).encode("utf-8")

                        processed_counter += 1
                        _report("downloading", 3, f"Downloading files ({processed_counter}/{total_cand})...", total_cand, processed_counter)
                        return _classify_imported_bytes(path, decoded_bytes)

                blob_results = await asyncio.gather(
                    *[_fetch_blob(path, sha) for path, sha in candidate_blobs]
                )
                for item in blob_results:
                    if item is None:
                        skipped_count += 1
                    else:
                        extracted.append(item)

                if tree_items and not extracted:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=(
                            f"Could not download any supported files from {gh_repo.full_name}. "
                            "Check repository permissions or GitHub API limits and retry."
                        ),
                    )

    _report("saving", 4, "Saving project files...", len(extracted), len(extracted))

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

    created_files: List[ProjectFile] = []
    try:
        for item in extracted:
            if item.file_type == "binary":
                storage_key = save_binary_asset(project.id, item.path, item.raw_bytes)
                content_hash = compute_bytes_sha256(item.raw_bytes)
                file_size = len(item.raw_bytes)
                mime_type = guess_mime_type(item.path)
                content_val = ""
            elif item.file_type == "folder":
                storage_key = None
                content_hash = compute_sha256("")
                file_size = 0
                mime_type = None
                content_val = ""
            else:
                storage_key = None
                content_hash = compute_sha256(item.text_content)
                file_size = len(item.raw_bytes) if item.raw_bytes else len(item.text_content.encode("utf-8"))
                mime_type = guess_mime_type(item.path)
                content_val = item.text_content

            pf = ProjectFile(
                project_id=project.id,
                name=filename_from_path(item.path),
                path=item.path,
                parent_dir=parent_dir_from_path(item.path),
                file_type=item.file_type,
                language=item.language,
                content=content_val,
                content_hash=content_hash,
                file_size=file_size,
                storage_path=storage_key,
                mime_type=mime_type,
                revision=1,
                updated_by=current_user.id,
                last_modified_by=current_user.id,
            )
            db.add(pf)
            created_files.append(pf)

        await db.flush()

        for pf in created_files:
            if pf.file_type == "text":
                db.add(
                    FileSnapshot(
                        file_id=pf.id,
                        revision=1,
                        text_content=pf.content,
                        version_hash=pf.content_hash,
                    )
                )
                db.add(
                    SourceRevisionEvent(
                        project_id=project.id,
                        file_id=pf.id,
                        revision=1,
                        updated_by=current_user.id,
                        previous_content="",
                        new_content=pf.content,
                        change_summary=f"Imported {pf.path} from {gh_repo.full_name}",
                    )
                )

        _report("preparing", 5, "Preparing workspace...", len(created_files), len(created_files))
        sync_project_workspace(project.id, created_files)

        await record_activity(
            db,
            project_id=project.id,
            actor_user_id=current_user.id,
            event_type="github_imported",
            description=f"imported {len(created_files)} files from {gh_repo.full_name}",
            meta={"github_full_name": gh_repo.full_name, "imported_files_count": len(created_files)},
        )

        await db.commit()
        await db.refresh(project)
    except Exception:
        await db.rollback()
        cleanup_project_storage(project.id)
        raise

    serialized = await _serialize_project(project, db, current_user.id)
    _report("completed", 6, f"Imported {len(created_files)} files successfully.", len(created_files), len(created_files))
    return GitHubImportResponse(
        project=serialized,
        imported_files_count=len(created_files),
        skipped_files_count=skipped_count,
    )


async def start_github_import_job(
    repository_id: str,
    current_user: User,
    provider_token: Optional[str] = None,
    custom_project_name: Optional[str] = None,
) -> GitHubImportProgressResponse:
    """Launch an async GitHub repository import job and return initial progress state."""
    job_id = str(uuid_mod.uuid4())
    job = ImportJobState(
        job_id=job_id,
        user_id=str(current_user.id),
        repository_id=repository_id,
    )
    _import_jobs[job_id] = job
    user_id = current_user.id

    def _cb(stage: str, step: int, msg: str, total: int, processed: int) -> None:
        job.stage = stage
        job.step_index = step
        job.message = msg
        job.total_files = total
        job.processed_files = processed

    async def _runner() -> None:
        async with AsyncSessionLocal() as session:
            u_res = await session.execute(select(User).where(User.id == user_id))
            user_obj = u_res.scalar_one_or_none()
            if not user_obj:
                job.status = "failed"
                job.error = "Authenticated user session not found."
                return
            try:
                result = await import_github_repository(
                    repository_id=repository_id,
                    current_user=user_obj,
                    db=session,
                    provider_token=provider_token,
                    custom_project_name=custom_project_name,
                    progress_cb=_cb,
                )
                job.status = "completed"
                job.stage = "completed"
                job.step_index = 6
                job.imported_files_count = result.imported_files_count
                job.skipped_files_count = result.skipped_files_count
                job.message = f"Imported {result.imported_files_count} files successfully."
                job.result = result
            except HTTPException as exc:
                job.status = "failed"
                detail = exc.detail
                if isinstance(detail, dict):
                    job.error = str(detail.get("message") or detail)
                else:
                    job.error = str(detail)
                job.message = job.error
            except Exception as exc:
                job.status = "failed"
                job.error = f"Repository import failed: {exc}"
                job.message = job.error

    asyncio.create_task(_runner())
    return _serialize_job(job)


def get_github_import_job(job_id: str, current_user: User) -> GitHubImportProgressResponse:
    job = _import_jobs.get(job_id)
    if not job or job.user_id != str(current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import job not found.")
    return _serialize_job(job)


def _serialize_job(job: ImportJobState) -> GitHubImportProgressResponse:
    return GitHubImportProgressResponse(
        job_id=job.job_id,
        repository_id=job.repository_id,
        status=job.status,
        stage=job.stage,
        step_index=job.step_index,
        total_steps=job.total_steps,
        message=job.message,
        total_files=job.total_files,
        processed_files=job.processed_files,
        imported_files_count=job.imported_files_count,
        skipped_files_count=job.skipped_files_count,
        error=job.error,
        result=job.result,
    )


async def get_user_github_token(user: User, db: AsyncSession) -> Optional[str]:
    """Return decrypted GitHub OAuth token strictly belonging to `user`, or None."""
    res = await db.execute(
        select(GitHubConnection).where(
            GitHubConnection.supabase_user_id == user.supabase_user_id,
            GitHubConnection.disconnected_at.is_(None),
        )
    )
    conn = res.scalar_one_or_none()
    if not conn or not conn.encrypted_access_token:
        return None
    return decrypt_token(conn.encrypted_access_token)


def _hash_oauth_state(raw_state: str) -> str:
    return hashlib.sha256(raw_state.strip().encode("utf-8")).hexdigest()


def _sanitize_oauth_redirect(redirect_to: Optional[str]) -> str:
    default_url = f"{settings.effective_frontend_url}/settings?tab=integrations"
    raw = (redirect_to or "").strip()
    if not raw:
        return default_url
    if raw.startswith("/") and not raw.startswith("//"):
        return f"{settings.effective_frontend_url}{raw}"[:500]
    parsed = urlparse(raw)
    allowed_origins = {
        settings.effective_frontend_url.rstrip("/"),
        settings.FRONTEND_ORIGIN.rstrip("/"),
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    }
    origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    if parsed.scheme in ("http", "https") and origin in allowed_origins:
        return raw[:500]
    return default_url[:500]


async def create_github_oauth_authorize_url(
    current_user: User,
    include_private: bool,
    db: AsyncSession,
    redirect_to: Optional[str] = None,
) -> GitHubOAuthAuthorizeResponse:
    """Create a CSRF-protected GitHub OAuth authorization URL with minimum required scopes."""
    client_id = (settings.GITHUB_CLIENT_ID or "").strip()
    if not client_id or not (settings.GITHUB_CLIENT_SECRET or "").strip():
        return GitHubOAuthAuthorizeResponse(authorize_url="", configured=False)

    scopes = "repo read:user user:email" if include_private else "read:user user:email"
    raw_state = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    state_row = GitHubOAuthState(
        supabase_user_id=current_user.supabase_user_id,
        state_token_hash=_hash_oauth_state(raw_state),
        scopes=scopes,
        redirect_to=_sanitize_oauth_redirect(redirect_to),
        expires_at=now + timedelta(minutes=10),
    )
    db.add(state_row)
    await db.commit()

    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": settings.effective_github_redirect_uri,
            "scope": scopes,
            "state": raw_state,
        }
    )
    return GitHubOAuthAuthorizeResponse(
        authorize_url=f"https://github.com/login/oauth/authorize?{params}",
        configured=True,
    )


async def handle_github_oauth_callback(
    code: str,
    state: str,
    db: AsyncSession,
) -> str:
    """Validate single-use OAuth state, exchange code for token, encrypt at rest, and sync repos."""
    if not code or not state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing OAuth code or state.")

    state_hash = _hash_oauth_state(state)
    res = await db.execute(select(GitHubOAuthState).where(GitHubOAuthState.state_token_hash == state_hash))
    state_row = res.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if not state_row or state_row.consumed_at is not None or state_row.expires_at < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired GitHub OAuth state.")

    state_row.consumed_at = now
    await db.commit()

    user_res = await db.execute(select(User).where(User.supabase_user_id == state_row.supabase_user_id))
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Authenticated CodeSync user not found.")

    async with httpx.AsyncClient(timeout=20.0) as client:
        token_resp = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": (settings.GITHUB_CLIENT_ID or "").strip(),
                "client_secret": (settings.GITHUB_CLIENT_SECRET or "").strip(),
                "code": code.strip(),
                "redirect_uri": settings.effective_github_redirect_uri,
            },
        )
        if token_resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="GitHub OAuth token exchange failed.")
        token_json = token_resp.json()
        access_token = (token_json.get("access_token") or "").strip()
        if not access_token:
            err_desc = token_json.get("error_description") or token_json.get("error") or "Authorization rejected."
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"GitHub OAuth failed: {err_desc}")

    await sync_user_github_repositories(current_user=user, provider_token=access_token, db=db)
    base_redirect = state_row.redirect_to or f"{settings.effective_frontend_url}/settings?tab=integrations"
    sep = "&" if "?" in base_redirect else "?"
    return f"{base_redirect}{sep}github_oauth=connected"


async def list_repository_branches(
    current_user: User,
    owner: str,
    repo: str,
    db: AsyncSession,
    provider_token: Optional[str] = None,
) -> List[GitHubBranchResponse]:
    """List branches for an authorized repository belonging to the connected GitHub user."""
    repo_res = await db.execute(
        select(GitHubRepository).where(
            GitHubRepository.supabase_user_id == current_user.supabase_user_id,
            GitHubRepository.full_name == f"{owner}/{repo}",
        )
    )
    repo_record = repo_res.scalar_one_or_none()
    if not repo_record:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Repository is not synced under your connected GitHub account.",
        )

    token = (provider_token or "").strip() or await get_user_github_token(current_user, db)
    if not token and repo_record.is_private:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authorization is required to list branches for private repositories.",
        )

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/branches",
            headers=_github_headers(token),
            params={"per_page": 100},
        )
        _raise_for_github_error(resp, f"listing branches for {owner}/{repo}")
        items = resp.json()

    branches: List[GitHubBranchResponse] = []
    for item in items:
        name = str(item.get("name") or "")
        if not name:
            continue
        commit_obj = item.get("commit") or {}
        branches.append(
            GitHubBranchResponse(
                name=name,
                is_default=(name == repo_record.default_branch),
                protected=bool(item.get("protected", False)),
                commit_sha=commit_obj.get("sha"),
            )
        )
    return branches


async def link_project_to_github_repo(
    project_id: UUID,
    repository_id: str,
    branch: Optional[str],
    import_files: bool,
    current_user: User,
    db: AsyncSession,
) -> Project:
    """Link an existing CodeSync project to a GitHub repository and branch (Owner/Admin/Editor)."""
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if project.owner_id != current_user.id:
        mem_res = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        mem = mem_res.scalar_one_or_none()
        if not mem or mem.role != MemberRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the Project Owner can commit and push changes to GitHub.",
            )

    repo_record = await _resolve_repo_record(repository_id, current_user, db)
    selected_branch = (branch or repo_record.default_branch or "main").strip()
    project.github_repository_id = repo_record.github_repository_id
    project.github_full_name = repo_record.full_name
    project.github_branch = selected_branch
    project.source_type = "github" if import_files else (project.source_type or "manual")

    if import_files:
        token = await get_user_github_token(current_user, db)
        async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
            archive_resp = await client.get(
                f"{GITHUB_API_BASE}/repos/{repo_record.github_owner}/{repo_record.repository_name}/zipball/{selected_branch}",
                headers=_github_headers(token),
            )
            _raise_for_github_error(archive_resp, f"downloading {repo_record.full_name}@{selected_branch}")
        entries, _ = _extract_zip_entries(archive_resp.content)
        existing_files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
        existing_by_path = {f.path: f for f in existing_files_res.scalars().all()}
        for entry in entries:
            if entry.file_type == "folder":
                if entry.path not in existing_by_path:
                    db.add(
                        ProjectFile(
                            project_id=project.id,
                            name=filename_from_path(entry.path),
                            path=entry.path,
                            parent_dir=parent_dir_from_path(entry.path),
                            file_type="folder",
                            language="plaintext",
                            content="",
                            file_size=0,
                            revision=1,
                            content_hash=compute_sha256(""),
                        )
                    )
            elif entry.file_type == "text":
                existing = existing_by_path.get(entry.path)
                if existing:
                    existing.content = entry.text_content
                    existing.file_size = len(entry.text_content.encode("utf-8"))
                    existing.content_hash = compute_sha256(entry.text_content)
                    existing.revision += 1
                else:
                    db.add(
                        ProjectFile(
                            project_id=project.id,
                            name=filename_from_path(entry.path),
                            path=entry.path,
                            parent_dir=parent_dir_from_path(entry.path),
                            file_type="text",
                            language=entry.language,
                            content=entry.text_content,
                            file_size=len(entry.text_content.encode("utf-8")),
                            revision=1,
                            content_hash=compute_sha256(entry.text_content),
                        )
                    )
        await sync_project_workspace(project.id, db)

    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="github_linked",
        description=f"{current_user.name} linked GitHub repository {repo_record.full_name} ({selected_branch})",
        meta={"repository": repo_record.full_name, "branch": selected_branch},
    )
    await db.commit()
    await db.refresh(project)
    return project


async def unlink_project_github_repo(
    project_id: UUID,
    current_user: User,
    db: AsyncSession,
) -> Project:
    """Disconnect a project from its linked GitHub repository (Owner-only)."""
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if project.owner_id != current_user.id:
        mem_res = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        mem = mem_res.scalar_one_or_none()
        if not mem or mem.role != MemberRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the Project Owner can commit and push changes to GitHub.",
            )

    prev_repo = project.github_full_name
    project.github_repository_id = None
    project.github_full_name = None
    project.github_branch = None

    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="github_unlinked",
        description=f"{current_user.name} disconnected GitHub repository {prev_repo or ''}".strip(),
        meta={"previous_repository": prev_repo},
    )
    await db.commit()
    await db.refresh(project)
    return project
