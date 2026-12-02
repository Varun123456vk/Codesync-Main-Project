"""
File operations, source revision tracking, and diff comparison API routes.
"""
import difflib
from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.deps import get_current_user, verify_project_access
from app.models.user import User, MemberRole
from app.models.file import ProjectFile, compute_sha256
from app.models.revision import SourceRevisionEvent
from app.schemas.file import (
    FileCreate,
    FileUpdate,
    FileRename,
    FileResponse,
    RevisionEventResponse,
    FileDiffResponse,
    DiffLine,
)
from app.services.collab_manager import collab_manager

router = APIRouter(prefix="/projects/{project_id}", tags=["Files & Revisions"])


def _detect_language(path: str, explicit: Optional[str] = None) -> str:
    if explicit:
        return explicit
    lower = path.lower()
    if lower.endswith(".py"):
        return "python"
    if lower.endswith(".ts") or lower.endswith(".tsx"):
        return "typescript"
    if lower.endswith(".js") or lower.endswith(".jsx"):
        return "javascript"
    if lower.endswith(".json"):
        return "json"
    if lower.endswith(".md"):
        return "markdown"
    if lower.endswith(".html"):
        return "html"
    if lower.endswith(".css"):
        return "css"
    return "plaintext"


def _compute_diff_lines(old_text: str, new_text: str) -> tuple[list[DiffLine], int, int]:
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    diff_lines: list[DiffLine] = []
    added_count = 0
    removed_count = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for idx in range(i2 - i1):
                diff_lines.append(
                    DiffLine(
                        type="context",
                        old_line=i1 + idx + 1,
                        new_line=j1 + idx + 1,
                        content=old_lines[i1 + idx],
                    )
                )
        elif tag in ("replace", "delete"):
            for idx in range(i1, i2):
                removed_count += 1
                diff_lines.append(
                    DiffLine(type="removed", old_line=idx + 1, new_line=None, content=old_lines[idx])
                )
            if tag == "replace":
                for idx in range(j1, j2):
                    added_count += 1
                    diff_lines.append(
                        DiffLine(type="added", old_line=None, new_line=idx + 1, content=new_lines[idx])
                    )
        elif tag == "insert":
            for idx in range(j1, j2):
                added_count += 1
                diff_lines.append(
                    DiffLine(type="added", old_line=None, new_line=idx + 1, content=new_lines[idx])
                )

    return diff_lines, added_count, removed_count


@router.get("/files", response_model=List[FileResponse])
async def list_files(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    result = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id).order_by(ProjectFile.path.asc())
    )
    files = result.scalars().all()
    user_ids = {f.last_modified_by for f in files if f.last_modified_by}
    users_map: dict[UUID, str] = {}
    if user_ids:
        u_res = await db.execute(select(User).where(User.id.in_(user_ids)))
        for u in u_res.scalars().all():
            users_map[u.id] = u.name or u.username

    return [
        FileResponse(
            id=f.id,
            project_id=f.project_id,
            path=f.path,
            language=f.language,
            content=f.content,
            content_hash=f.content_hash,
            revision=f.revision,
            last_modified_by=f.last_modified_by,
            last_modified_by_name=users_map.get(f.last_modified_by) if f.last_modified_by else None,
            created_at=f.created_at,
            updated_at=f.updated_at,
        )
        for f in files
    ]


@router.post("/files", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def create_file(
    project_id: UUID,
    file_in: FileCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    clean_path = file_in.path.lstrip("/")
    existing = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean_path)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File already exists at this path")

    project.current_revision += 1
    pf = ProjectFile(
        project_id=project_id,
        path=clean_path,
        language=_detect_language(clean_path, file_in.language),
        content=file_in.content,
        content_hash=compute_sha256(file_in.content),
        revision=project.current_revision,
        last_modified_by=current_user.id,
    )
    db.add(pf)
    await db.flush()
    db.add(
        SourceRevisionEvent(
            project_id=project_id,
            file_id=pf.id,
            revision=project.current_revision,
            updated_by=current_user.id,
            previous_content="",
            new_content=file_in.content,
            change_summary=f"Created {clean_path}",
        )
    )
    await db.commit()
    await db.refresh(pf)
    return FileResponse(
        id=pf.id,
        project_id=pf.project_id,
        path=pf.path,
        language=pf.language,
        content=pf.content,
        content_hash=pf.content_hash,
        revision=pf.revision,
        last_modified_by=pf.last_modified_by,
        last_modified_by_name=current_user.name or current_user.username,
        created_at=pf.created_at,
        updated_at=pf.updated_at,
    )


@router.get("/files/{file_id}", response_model=FileResponse)
async def get_file(
    project_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.id == file_id)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return FileResponse(
        id=pf.id,
        project_id=pf.project_id,
        path=pf.path,
        language=pf.language,
        content=pf.content,
        content_hash=pf.content_hash,
        revision=pf.revision,
        last_modified_by=pf.last_modified_by,
        created_at=pf.created_at,
        updated_at=pf.updated_at,
    )


@router.patch("/files/{file_id}", response_model=FileResponse)
async def update_file(
    project_id: UUID,
    file_id: UUID,
    file_in: FileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.id == file_id)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    new_hash = compute_sha256(file_in.content)
    if new_hash == pf.content_hash:
        return FileResponse(
            id=pf.id,
            project_id=pf.project_id,
            path=pf.path,
            language=pf.language,
            content=pf.content,
            content_hash=pf.content_hash,
            revision=pf.revision,
            last_modified_by=pf.last_modified_by,
            last_modified_by_name=current_user.name or current_user.username,
            created_at=pf.created_at,
            updated_at=pf.updated_at,
        )

    previous_content = pf.content
    project.current_revision += 1
    pf.content = file_in.content
    pf.content_hash = new_hash
    pf.revision = project.current_revision
    pf.last_modified_by = current_user.id

    summary = file_in.change_summary or f"Modified {pf.path}"
    db.add(
        SourceRevisionEvent(
            project_id=project_id,
            file_id=pf.id,
            revision=project.current_revision,
            updated_by=current_user.id,
            previous_content=previous_content,
            new_content=file_in.content,
            change_summary=summary,
        )
    )
    await db.commit()
    await db.refresh(pf)

    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "revision_updated",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "file_path": pf.path,
            "revision": project.current_revision,
            "updated_by": current_user.name or current_user.username,
            "content_hash": new_hash,
        },
    )

    return FileResponse(
        id=pf.id,
        project_id=pf.project_id,
        path=pf.path,
        language=pf.language,
        content=pf.content,
        content_hash=pf.content_hash,
        revision=pf.revision,
        last_modified_by=pf.last_modified_by,
        last_modified_by_name=current_user.name or current_user.username,
        created_at=pf.created_at,
        updated_at=pf.updated_at,
    )


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    project_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.id == file_id)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    await db.delete(pf)
    await db.commit()
    return None


@router.get("/revisions", response_model=List[RevisionEventResponse])
async def list_revisions(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(SourceRevisionEvent)
        .options(selectinload(SourceRevisionEvent.file), selectinload(SourceRevisionEvent.author))
        .where(SourceRevisionEvent.project_id == project_id)
        .order_by(SourceRevisionEvent.revision.desc(), SourceRevisionEvent.created_at.desc())
        .limit(50)
    )
    events = res.scalars().all()
    return [
        RevisionEventResponse(
            id=e.id,
            project_id=e.project_id,
            file_id=e.file_id,
            file_path=e.file.path if e.file else None,
            revision=e.revision,
            updated_by=e.updated_by,
            updated_by_name=(e.author.name or e.author.username) if e.author else "System",
            change_summary=e.change_summary,
            created_at=e.created_at,
        )
        for e in events
    ]


@router.get("/files/{file_id}/diff", response_model=FileDiffResponse)
async def get_file_diff(
    project_id: UUID,
    file_id: UUID,
    from_revision: Optional[int] = Query(None),
    to_revision: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    file_res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.id == file_id)
    )
    pf = file_res.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    events_res = await db.execute(
        select(SourceRevisionEvent)
        .options(selectinload(SourceRevisionEvent.author))
        .where(SourceRevisionEvent.project_id == project_id, SourceRevisionEvent.file_id == file_id)
        .order_by(SourceRevisionEvent.revision.asc())
    )
    events = events_res.scalars().all()

    prev_content = ""
    latest_content = pf.content
    from_rev = from_revision if from_revision is not None else max(1, pf.revision - 1)
    to_rev = to_revision if to_revision is not None else pf.revision
    updated_by_name = None

    if events:
        target_ev = next((e for e in reversed(events) if e.revision <= to_rev), events[-1])
        latest_content = target_ev.new_content if target_ev.new_content is not None else pf.content
        updated_by_name = (target_ev.author.name or target_ev.author.username) if target_ev.author else None
        older_ev = next((e for e in reversed(events) if e.revision <= from_rev), None)
        if older_ev and older_ev.revision < target_ev.revision:
            prev_content = older_ev.new_content or ""
        else:
            prev_content = target_ev.previous_content or ""

    lines, added_count, removed_count = _compute_diff_lines(prev_content, latest_content)
    return FileDiffResponse(
        file_id=pf.id,
        file_path=pf.path,
        from_revision=from_rev,
        to_revision=to_rev,
        updated_by_name=updated_by_name,
        added_count=added_count,
        removed_count=removed_count,
        lines=lines,
        previous_content=prev_content,
        latest_content=latest_content,
    )


@router.get("/changes", response_model=List[FileDiffResponse])
async def get_project_changes(
    project_id: UUID,
    since_revision: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    files = files_res.scalars().all()
    diffs: list[FileDiffResponse] = []
    for pf in files:
        if since_revision is not None and pf.revision <= since_revision:
            continue
        diff = await get_file_diff(
            project_id=project_id,
            file_id=pf.id,
            from_revision=since_revision,
            to_revision=pf.revision,
            current_user=current_user,
            db=db,
        )
        if diff.added_count > 0 or diff.removed_count > 0:
            diffs.append(diff)
    return diffs
