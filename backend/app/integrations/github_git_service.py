"""
Real Git Operations Service for CodeSync IDE Projects:
- Uses real `git` CLI subprocesses inside backend/storage/git_workspaces/{project_id}
- Never embeds or logs GitHub OAuth tokens in remote URLs, .git/config, or command args
- Uses a transient GIT_ASKPASS script for authenticated fetch/pull/push
- Enforces per-project asyncio locks and project membership RBAC
- Synchronizes live CollaborationManager & PostgreSQL ProjectFile state cleanly
"""
from __future__ import annotations

import asyncio
import logging
import os
import stat
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.github_service import get_user_github_token
from app.models.file import (
    FileSnapshot,
    ProjectFile,
    compute_sha256,
    filename_from_path,
    parent_dir_from_path,
)
from app.models.github import GitHubRepository
from app.models.project import Project
from app.models.revision import SourceRevisionEvent
from app.models.user import MemberRole, ProjectMember, User
from app.schemas.github import (
    GitHubBranchResponse as GitBranchResponse,
    GitCollaboratorWarning,
    GitCommitResponse,
    GitDiffResponse,
    GitPullResponse,
    GitPushResponse,
    GitStatusFile,
    GitStatusResponse,
)
from app.services.collab_manager import collab_manager
from app.services.workspace_events import record_activity

logger = logging.getLogger("codesync.integrations.git")

GIT_WORKSPACES_ROOT = Path(__file__).resolve().parent.parent.parent / "storage" / "git_workspaces"
_project_locks: Dict[str, asyncio.Lock] = {}


def _get_project_lock(project_id: UUID) -> asyncio.Lock:
    key = str(project_id)
    if key not in _project_locks:
        _project_locks[key] = asyncio.Lock()
    return _project_locks[key]


def _infer_lang(path: str) -> str:
    ext = Path(path).suffix.lower()
    return {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".jsx": "javascript",
        ".json": "json",
        ".html": "html",
        ".css": "css",
        ".md": "markdown",
        ".sql": "sql",
        ".yml": "yaml",
        ".yaml": "yaml",
        ".sh": "shell",
    }.get(ext, "plaintext")


async def _require_project_access(
    project_id: UUID,
    current_user: User,
    db: AsyncSession,
    *,
    require_write: bool = False,
) -> Project:
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if project.owner_id == current_user.id:
        return project

    mem_res = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == current_user.id,
        )
    )
    mem = mem_res.scalar_one_or_none()
    if not mem:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this project.")
    if require_write and mem.role != MemberRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Project Owner can commit and push changes to GitHub.",
        )
    return project


async def _run_git(
    cwd: Path,
    args: List[str],
    *,
    token: Optional[str] = None,
    timeout: float = 45.0,
) -> Tuple[int, str, str]:
    """Execute `git` in `cwd` using a transient GIT_ASKPASS script when `token` is provided."""
    askpass_dir: Optional[tempfile.TemporaryDirectory] = None
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "TEMP": tempfile.gettempdir(),
        "TMP": tempfile.gettempdir(),
        "HOME": str(cwd),
        "GIT_TERMINAL_PROMPT": "0",
    }
    if token:
        askpass_dir = tempfile.TemporaryDirectory(prefix="cs_git_auth_")
        if os.name == "nt":
            script_path = Path(askpass_dir.name) / "askpass.bat"
            script_path.write_text(
                "@echo off\r\n"
                "echo %* | findstr /I \"Username\" >nul && (echo %CODESYNC_GIT_USER%) || (echo %CODESYNC_GIT_TOKEN%)\r\n",
                encoding="utf-8",
            )
        else:
            script_path = Path(askpass_dir.name) / "askpass.sh"
            script_path.write_text(
                "#!/bin/sh\n"
                'case "$1" in *Username*) echo "$CODESYNC_GIT_USER";; *) echo "$CODESYNC_GIT_TOKEN";; esac\n',
                encoding="utf-8",
            )
            os.chmod(script_path, stat.S_IRUSR | stat.S_IXUSR)
        env["GIT_ASKPASS"] = str(script_path)
        env["CODESYNC_GIT_USER"] = "x-access-token"
        env["CODESYNC_GIT_TOKEN"] = token

    try:
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=str(cwd),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (
            int(proc.returncode or 0),
            stdout_b.decode("utf-8", errors="replace"),
            stderr_b.decode("utf-8", errors="replace"),
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Git operation timed out while communicating with remote.",
        ) from exc
    finally:
        if askpass_dir is not None:
            askpass_dir.cleanup()


def _safe_rel_path(rel_path: str) -> str:
    clean = (rel_path or "").strip().lstrip("/\\").replace("\\", "/")
    if not clean or ".." in Path(clean).parts or clean.startswith(".git"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid file path: {rel_path}")
    return clean


async def _ensure_repo_initialized(
    project: Project,
    current_user: User,
    db: AsyncSession,
    *,
    require_remote: bool = False,
) -> Tuple[Path, Optional[str]]:
    """Ensure local git repo exists for `project`; optionally initialize or fetch remote."""
    GIT_WORKSPACES_ROOT.mkdir(parents=True, exist_ok=True)
    repo_dir = GIT_WORKSPACES_ROOT / str(project.id)
    repo_dir.mkdir(parents=True, exist_ok=True)

    token: Optional[str] = None
    remote_url: Optional[str] = None
    if project.github_full_name:
        remote_url = f"https://github.com/{project.github_full_name}.git"
        token = await get_user_github_token(current_user, db)
        if require_remote and not token:
            repo_res = await db.execute(
                select(GitHubRepository).where(
                    GitHubRepository.supabase_user_id == current_user.supabase_user_id,
                    GitHubRepository.full_name == project.github_full_name,
                )
            )
            repo_row = repo_res.scalar_one_or_none()
            if repo_row is None or repo_row.is_private:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Connect your GitHub account in Settings before pushing or pulling.",
                )

    if not (repo_dir / ".git").exists():
        branch = (project.github_branch or "main").strip()
        if remote_url and token:
            rc, _, err = await _run_git(
                repo_dir,
                ["clone", "--branch", branch, remote_url, "."],
                token=token,
            )
            if rc != 0:
                # Fallback: empty repo or branch not yet on remote -> git init + remote add
                await _run_git(repo_dir, ["init", "-b", branch])
                await _run_git(repo_dir, ["remote", "add", "origin", remote_url])
        else:
            await _run_git(repo_dir, ["init", "-b", branch])
            if remote_url:
                await _run_git(repo_dir, ["remote", "add", "origin", remote_url])
    elif remote_url:
        rc, out, _ = await _run_git(repo_dir, ["remote", "get-url", "origin"])
        if rc != 0:
            await _run_git(repo_dir, ["remote", "add", "origin", remote_url])
        elif out.strip() != remote_url:
            await _run_git(repo_dir, ["remote", "set-url", "origin", remote_url])

    return repo_dir, token


async def _sync_db_and_live_crdt_to_workdir(project: Project, repo_dir: Path, db: AsyncSession) -> None:
    """Materialize latest synchronized CodeSync files (including live Yjs text) into repo_dir."""
    files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
    db_files = files_res.scalars().all()
    active_text_paths = set()

    for pf in db_files:
        if pf.file_type == "folder":
            continue
        rel = (pf.path or "").lstrip("/\\").replace("\\", "/")
        if not rel or rel.startswith(".git"):
            continue
        target = (repo_dir / rel).resolve()
        if not str(target).startswith(str(repo_dir.resolve())):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if pf.file_type == "text":
            room_id = f"{project.id}:{pf.id}"
            live_text = collab_manager.doc_texts.get(room_id)
            content = live_text if live_text is not None else (pf.content or "")
            target.write_text(content, encoding="utf-8")
            active_text_paths.add(rel)

    # Remove tracked/working text files deleted in CodeSync (never touching .git/)
    for existing in repo_dir.rglob("*"):
        if ".git" in existing.parts or existing.is_dir():
            continue
        rel = existing.relative_to(repo_dir).as_posix()
        if rel not in active_text_paths and not any(
            pf.path.lstrip("/\\").replace("\\", "/") == rel for pf in db_files if pf.file_type == "binary"
        ):
            try:
                existing.unlink()
            except OSError:
                pass


async def _sync_workdir_back_to_db(project: Project, repo_dir: Path, author: User, db: AsyncSession) -> int:
    """Persist pulled/checked-out working tree files back into CodeSync PostgreSQL ProjectFile."""
    files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
    by_path = {pf.path.lstrip("/\\").replace("\\", "/"): pf for pf in files_res.scalars().all()}
    updated_count = 0
    changed_events: List[Tuple[str, str, str, int]] = []

    for disk_file in repo_dir.rglob("*"):
        if ".git" in disk_file.parts or disk_file.is_dir():
            continue
        rel = disk_file.relative_to(repo_dir).as_posix()
        try:
            text_val = disk_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new_hash = compute_sha256(text_val)
        existing = by_path.get(rel)
        if existing:
            if existing.content_hash != new_hash:
                existing.content = text_val
                existing.file_size = len(text_val.encode("utf-8"))
                existing.content_hash = new_hash
                existing.revision += 1
                db.add(
                    FileSnapshot(
                        file_id=existing.id,
                        revision=existing.revision,
                        text_content=text_val,
                        version_hash=new_hash,
                    )
                )
                room_id = f"{project.id}:{existing.id}"
                collab_manager.doc_texts[room_id] = text_val
                changed_events.append(("file_updated", str(existing.id), rel, existing.revision))
                updated_count += 1
        else:
            pf = ProjectFile(
                project_id=project.id,
                name=filename_from_path(rel),
                path=rel,
                parent_dir=parent_dir_from_path(rel),
                file_type="text",
                language=_infer_lang(rel),
                content=text_val,
                file_size=len(text_val.encode("utf-8")),
                revision=1,
                content_hash=new_hash,
            )
            db.add(pf)
            await db.flush()
            changed_events.append(("file_created", str(pf.id), rel, 1))
            updated_count += 1

    await db.commit()
    for ev_type, fid, rel_path, rev in changed_events:
        await collab_manager.broadcast_project_event(
            str(project.id),
            {
                "type": ev_type,
                "project_id": str(project.id),
                "file_id": fid,
                "file_path": rel_path,
                "revision": rev,
                "updated_by": author.full_name or author.name or author.username,
            },
        )
    return updated_count


def _active_collaborator_warnings(project_id: UUID, current_user: User) -> List[GitCollaboratorWarning]:
    presence = collab_manager.project_presence.get(str(project_id), {})
    warnings: List[GitCollaboratorWarning] = []
    for uid, info in presence.items():
        if str(uid) == str(current_user.id):
            continue
        warnings.append(
            GitCollaboratorWarning(
                user_id=str(uid),
                name=str(info.get("name") or "Collaborator"),
                active_file=str(info.get("active_file") or ""),
            )
        )
    return warnings


def _parse_porcelain_status(output: str) -> Tuple[List[GitStatusFile], bool]:
    files: List[GitStatusFile] = []
    has_conflicts = False
    for line in output.splitlines():
        if len(line) < 4:
            continue
        x, y = line[0], line[1]
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1].strip()
        if x == "U" or y == "U" or (x == "A" and y == "A") or (x == "D" and y == "D"):
            has_conflicts = True
            files.append(GitStatusFile(path=path, status="conflicted", staged=False))
            continue
        if x == "?" and y == "?":
            files.append(GitStatusFile(path=path, status="added", staged=False))
            continue
        if x != " ":
            st = {"M": "modified", "A": "added", "D": "deleted", "R": "renamed"}.get(x, "modified")
            files.append(GitStatusFile(path=path, status=st, staged=True))
        if y != " ":
            st = {"M": "modified", "A": "added", "D": "deleted", "R": "renamed"}.get(y, "modified")
            files.append(GitStatusFile(path=path, status=st, staged=False))
    return files, has_conflicts


async def get_git_status(project_id: UUID, current_user: User, db: AsyncSession) -> GitStatusResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=False)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db, require_remote=False)
        await _sync_db_and_live_crdt_to_workdir(project, repo_dir, db)

        _, br_out, _ = await _run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
        branch = br_out.strip()
        if not branch or branch == "HEAD":
            branch = project.github_branch or "main"

        _, st_out, _ = await _run_git(repo_dir, ["status", "--porcelain=v1", "-uall"])
        files, has_conflicts = _parse_porcelain_status(st_out)

        ahead, behind = 0, 0
        rc, ab_out, _ = await _run_git(repo_dir, ["rev-list", "--left-right", "--count", f"origin/{branch}...HEAD"])
        if rc == 0 and "\t" in ab_out.strip():
            parts = ab_out.strip().split("\t")
            behind, ahead = int(parts[0]), int(parts[1])

    collabs = _active_collaborator_warnings(project_id, current_user)
    contrib_res = await db.execute(
        select(User.full_name, User.username, User.email)
        .join(SourceRevisionEvent, SourceRevisionEvent.updated_by == User.id)
        .where(SourceRevisionEvent.project_id == project_id)
        .order_by(SourceRevisionEvent.created_at.desc())
        .limit(12)
    )
    recent_contributors: List[str] = []
    for full_name, username, email in contrib_res.all():
        label = (full_name or username or email or "").strip()
        if label and label not in recent_contributors:
            recent_contributors.append(label)
        if len(recent_contributors) >= 5:
            break

    warning = (
        f"{len(collabs)} collaborator(s) currently active in this workspace. Review live edits before committing."
        if collabs
        else None
    )
    return GitStatusResponse(
        linked=bool(project.github_full_name),
        repository_full_name=project.github_full_name,
        branch=branch,
        ahead=ahead,
        behind=behind,
        has_conflicts=has_conflicts,
        files=files,
        active_collaborators=collabs,
        recent_contributors=recent_contributors,
        warning=warning,
    )


async def get_git_diff(
    project_id: UUID,
    path: str,
    staged: bool,
    current_user: User,
    db: AsyncSession,
) -> GitDiffResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=False)
    safe_path = _safe_rel_path(path)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        await _sync_db_and_live_crdt_to_workdir(project, repo_dir, db)
        args = ["diff", "--staged", "--", safe_path] if staged else ["diff", "--", safe_path]
        rc, out, _ = await _run_git(repo_dir, args)
        if rc == 0 and not out.strip() and not staged:
            # Untracked file preview as unified-style added diff
            target = repo_dir / safe_path
            if target.exists() and target.is_file():
                lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
                out = f"--- /dev/null\n+++ b/{safe_path}\n@@ -0,0 +1,{len(lines)} @@\n" + "\n".join(
                    f"+{ln}" for ln in lines
                )
    return GitDiffResponse(path=safe_path, staged=staged, diff=out)


async def stage_git_paths(project_id: UUID, paths: List[str], current_user: User, db: AsyncSession) -> GitStatusResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        await _sync_db_and_live_crdt_to_workdir(project, repo_dir, db)
        if paths:
            safe_paths = [_safe_rel_path(p) for p in paths]
            rc, _, err = await _run_git(repo_dir, ["add", "--", *safe_paths])
        else:
            rc, _, err = await _run_git(repo_dir, ["add", "-A"])
        if rc != 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"git add failed: {err.strip()}")
    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_stage",
        description=f"{current_user.name} staged {len(paths) if paths else 'all'} change(s)",
        meta={"paths": paths},
    )
    await db.commit()
    return await get_git_status(project_id, current_user, db)


async def unstage_git_paths(project_id: UUID, paths: List[str], current_user: User, db: AsyncSession) -> GitStatusResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        has_head_rc, _, _ = await _run_git(repo_dir, ["rev-parse", "--verify", "HEAD"])
        if has_head_rc == 0:
            args = ["reset", "HEAD", "--", *[_safe_rel_path(p) for p in paths]] if paths else ["reset", "HEAD"]
        else:
            args = ["rm", "--cached", "-r", "--", *[_safe_rel_path(p) for p in paths]] if paths else ["rm", "--cached", "-r", "."]
        rc, _, err = await _run_git(repo_dir, args)
        if rc != 0 and "did not match" not in err:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"git unstage failed: {err.strip()}")
    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_unstage",
        description=f"{current_user.name} unstaged {len(paths) if paths else 'all'} change(s)",
        meta={"paths": paths},
    )
    await db.commit()
    return await get_git_status(project_id, current_user, db)


async def commit_git_changes(
    project_id: UUID,
    message: str,
    current_user: User,
    db: AsyncSession,
) -> GitCommitResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Commit message cannot be empty.")

    author_name = current_user.name or current_user.username or "CodeSync Developer"
    author_email = current_user.email or "developer@codesync.local"

    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        await _sync_db_and_live_crdt_to_workdir(project, repo_dir, db)
        await _run_git(repo_dir, ["config", "user.name", author_name])
        await _run_git(repo_dir, ["config", "user.email", author_email])

        _, staged_out, _ = await _run_git(repo_dir, ["diff", "--cached", "--name-only"])
        staged_files = [ln for ln in staged_out.splitlines() if ln.strip()]
        if not staged_files:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No staged changes to commit.")

        rc, _, err = await _run_git(repo_dir, ["commit", "-m", clean_msg])
        if rc != 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Commit failed: {err.strip()}")
        _, sha_out, _ = await _run_git(repo_dir, ["rev-parse", "--short", "HEAD"])
        commit_sha = sha_out.strip()

    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_commit",
        description=f"{author_name} committed {len(staged_files)} file(s): {clean_msg} ({commit_sha})",
        meta={"commit_sha": commit_sha, "files_count": len(staged_files)},
    )
    await db.commit()
    return GitCommitResponse(
        commit_sha=commit_sha,
        message=clean_msg,
        author_name=author_name,
        author_email=author_email,
        committed_files_count=len(staged_files),
    )


async def push_git_changes(project_id: UUID, current_user: User, db: AsyncSession) -> GitPushResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    if not project.github_full_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No GitHub repository linked to this project.")

    async with _get_project_lock(project_id):
        repo_dir, token = await _ensure_repo_initialized(project, current_user, db, require_remote=True)
        if not token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Connect your GitHub account to push.")
        _, br_out, _ = await _run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
        branch = br_out.strip() or project.github_branch or "main"

        rc, out, err = await _run_git(repo_dir, ["push", "-u", "origin", branch], token=token)
        combined = f"{out}\n{err}".strip()
        if rc != 0:
            lower = combined.lower()
            if "authentication failed" in lower or "403" in lower or "401" in lower:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="GitHub authentication or repository permission rejected push. Reconnect GitHub with repo scope.",
                )
            if "non-fast-forward" in lower or "rejected" in lower or "fetch first" in lower:
                await record_activity(
                    db=db,
                    project_id=project.id,
                    actor_user_id=current_user.id,
                    event_type="git_push_rejected",
                    description=f"Git push by {current_user.name} rejected (non-fast-forward) on '{branch}'",
                    meta={"branch": branch, "result": "rejected_non_fast_forward"},
                )
                await db.commit()
                return GitPushResponse(
                    pushed=False,
                    branch=branch,
                    summary="Push rejected because remote has newer commits.",
                    rejected_reason="non_fast_forward",
                )
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Git push failed: {combined}")

    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_push",
        description=f"{current_user.name} pushed branch '{branch}' to {project.github_full_name}",
        meta={"branch": branch, "repository": project.github_full_name},
    )
    await db.commit()
    return GitPushResponse(
        pushed=True,
        branch=branch,
        summary=f"Successfully pushed '{branch}' to {project.github_full_name}.",
    )


async def pull_git_changes(project_id: UUID, current_user: User, db: AsyncSession) -> GitPullResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    if not project.github_full_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No GitHub repository linked to this project.")

    async with _get_project_lock(project_id):
        repo_dir, token = await _ensure_repo_initialized(project, current_user, db, require_remote=True)
        _, br_out, _ = await _run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
        branch = br_out.strip() or project.github_branch or "main"

        rc, out, err = await _run_git(repo_dir, ["pull", "--no-rebase", "origin", branch], token=token)
        combined = f"{out}\n{err}".strip()
        _, st_out, _ = await _run_git(repo_dir, ["status", "--porcelain=v1"])
        files, has_conflicts = _parse_porcelain_status(st_out)
        conflict_files = [f.path for f in files if f.status == "conflicted"]

        if rc != 0 and not has_conflicts:
            if "authentication failed" in combined.lower() or "403" in combined.lower():
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="GitHub authentication failed during pull.")
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Git pull failed: {combined}")

        updated = await _sync_workdir_back_to_db(project, repo_dir, current_user, db)

    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_pull",
        description=f"{current_user.name} pulled '{branch}' ({updated} file(s) updated)",
        meta={"branch": branch, "has_conflicts": has_conflicts},
    )
    await db.commit()
    return GitPullResponse(
        pulled=not has_conflicts,
        branch=branch,
        summary="Merge conflict detected during pull." if has_conflicts else f"Pulled latest changes from '{branch}'.",
        updated_files_count=updated,
        has_conflicts=has_conflicts,
        conflict_files=conflict_files,
    )


async def fetch_git_remote(project_id: UUID, current_user: User, db: AsyncSession) -> GitStatusResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=False)
    if not project.github_full_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No GitHub repository linked to this project.")
    async with _get_project_lock(project_id):
        repo_dir, token = await _ensure_repo_initialized(project, current_user, db, require_remote=True)
        rc, _, err = await _run_git(repo_dir, ["fetch", "origin"], token=token)
        if rc != 0:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Git fetch failed: {err.strip()}")
    return await get_git_status(project_id, current_user, db)


async def list_local_branches(project_id: UUID, current_user: User, db: AsyncSession) -> List[GitBranchResponse]:
    project = await _require_project_access(project_id, current_user, db, require_write=False)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        rc, out, _ = await _run_git(repo_dir, ["branch", "--format=%(HEAD)|%(refname:short)|%(objectname:short)"])
        branches: List[GitBranchResponse] = []
        if rc == 0:
            for ln in out.splitlines():
                parts = ln.split("|")
                if len(parts) >= 2 and parts[1].strip():
                    branches.append(
                        GitBranchResponse(
                            name=parts[1].strip(),
                            is_default=(parts[0].strip() == "*"),
                            commit_sha=parts[2].strip() if len(parts) > 2 else None,
                        )
                    )
        if not branches:
            branches.append(GitBranchResponse(name=project.github_branch or "main", is_default=True))
    return branches


def _validate_branch_name(raw_name: str) -> str:
    clean = (raw_name or "").strip()
    if (
        not clean
        or clean.startswith("-")
        or clean.endswith(".")
        or clean.endswith(".lock")
        or ".." in clean
        or any(ch in clean for ch in (" ", "\t", "\n", "\r", "~", "^", ":", "\\", "?", "*", "["))
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid branch name.")
    return clean


async def create_branch(
    project_id: UUID,
    name: str,
    checkout: bool,
    current_user: User,
    db: AsyncSession,
) -> List[GitBranchResponse]:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    clean_name = _validate_branch_name(name)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        args = ["checkout", "-b", clean_name] if checkout else ["branch", clean_name]
        rc, _, err = await _run_git(repo_dir, args)
        if rc != 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Create branch failed: {err.strip()}")
        if checkout:
            project.github_branch = clean_name
            await db.commit()
    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_branch_create",
        description=f"{current_user.name} created branch '{clean_name}'",
        meta={"branch": clean_name, "checkout": checkout},
    )
    await db.commit()
    return await list_local_branches(project_id, current_user, db)


async def checkout_branch(project_id: UUID, branch: str, current_user: User, db: AsyncSession) -> GitStatusResponse:
    project = await _require_project_access(project_id, current_user, db, require_write=True)
    clean_branch = _validate_branch_name(branch)
    async with _get_project_lock(project_id):
        repo_dir, _ = await _ensure_repo_initialized(project, current_user, db)
        rc, _, err = await _run_git(repo_dir, ["checkout", clean_branch])
        if rc != 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Switch branch failed: {err.strip()}")
        project.github_branch = clean_branch
        await _sync_workdir_back_to_db(project, repo_dir, current_user, db)
        await db.commit()
    await record_activity(
        db=db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="git_checkout",
        description=f"{current_user.name} switched branch to '{clean_branch}'",
        meta={"branch": clean_branch},
    )
    await db.commit()
    return await get_git_status(project_id, current_user, db)
