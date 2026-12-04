"""
File operations, source revision tracking, FileSnapshot persistence, and diff comparison API routes.
"""
import ast
import difflib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.deps import get_current_user, verify_project_access
from app.execution.sandbox_manager import validate_safe_relative_path
from app.models.user import User, MemberRole
from app.models.file import (
    ProjectFile,
    FileSnapshot,
    compute_sha256,
    filename_from_path,
    parent_dir_from_path,
)
from app.models.revision import SourceRevisionEvent
from app.schemas.file import (
    DiagnosticItem,
    DiagnosticsRequest,
    DiagnosticsResponse,
    FileCreate,
    FileUpdate,
    FileResponse,
    FolderCreate,
    RevisionEventResponse,
    FileDiffResponse,
    DiffLine,
)
from app.debugging.docker_debug_manager import docker_debug_manager
from app.services.collab_manager import collab_manager
from app.services.project_storage import (
    compute_bytes_sha256,
    delete_stored_asset,
    guess_mime_type,
    read_binary_asset,
    rename_stored_asset,
    save_binary_asset,
)
from app.services.workspace_events import record_activity

router = APIRouter(prefix="/projects/{project_id}", tags=["Files & Revisions"])


def _detect_language(path: str, explicit: Optional[str] = None) -> str:
    if explicit:
        return explicit
    lower = path.lower()
    ext_map = {
        ".py": "python",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".js": "javascript",
        ".jsx": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",
        ".json": "json",
        ".md": "markdown",
        ".html": "html",
        ".htm": "html",
        ".css": "css",
        ".scss": "scss",
        ".yml": "yaml",
        ".yaml": "yaml",
        ".sql": "sql",
        ".sh": "shell",
        ".xml": "xml",
        ".svg": "xml",
        ".toml": "ini",
    }
    for ext, lang in ext_map.items():
        if lower.endswith(ext):
            return lang
    return "plaintext"


def _serialize_file(pf: ProjectFile, author_name: Optional[str] = None) -> FileResponse:
    return FileResponse(
        id=pf.id,
        project_id=pf.project_id,
        name=pf.name or filename_from_path(pf.path),
        path=pf.path,
        parent_dir=pf.parent_dir if pf.parent_dir is not None else parent_dir_from_path(pf.path),
        file_type=pf.file_type or "text",
        language=pf.language,
        content=pf.content,
        content_hash=pf.content_hash,
        file_size=pf.file_size if pf.file_size is not None else len((pf.content or "").encode("utf-8")),
        storage_path=pf.storage_path,
        mime_type=pf.mime_type,
        revision=pf.revision,
        updated_by=pf.updated_by or pf.last_modified_by,
        last_modified_by=pf.last_modified_by or pf.updated_by,
        last_modified_by_name=author_name,
        created_at=pf.created_at,
        updated_at=pf.updated_at,
    )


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
    user_ids = {f.updated_by or f.last_modified_by for f in files if (f.updated_by or f.last_modified_by)}
    users_map: dict[UUID, str] = {}
    if user_ids:
        u_res = await db.execute(select(User).where(User.id.in_(user_ids)))
        for u in u_res.scalars().all():
            users_map[u.id] = u.name or u.username

    return [
        _serialize_file(f, users_map.get(f.updated_by or f.last_modified_by) if (f.updated_by or f.last_modified_by) else None)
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
    clean_path = validate_safe_relative_path(file_in.path)
    existing = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean_path)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File or folder already exists at this path")

    is_folder = (file_in.file_type or "text").lower() == "folder"
    project.current_revision += 1
    body = "" if is_folder else file_in.content
    content_hash = compute_sha256(body)
    pf = ProjectFile(
        project_id=project_id,
        name=filename_from_path(clean_path),
        path=clean_path,
        parent_dir=parent_dir_from_path(clean_path),
        file_type="folder" if is_folder else "text",
        language="folder" if is_folder else _detect_language(clean_path, file_in.language),
        content=body,
        content_hash=content_hash,
        file_size=0 if is_folder else len(body.encode("utf-8")),
        revision=project.current_revision,
        updated_by=current_user.id,
        last_modified_by=current_user.id,
    )
    db.add(pf)
    await db.flush()
    if not is_folder:
        db.add(
            FileSnapshot(
                file_id=pf.id,
                revision=pf.revision,
                text_content=body,
                version_hash=content_hash,
            )
        )
        db.add(
            SourceRevisionEvent(
                project_id=project_id,
                file_id=pf.id,
                revision=project.current_revision,
                updated_by=current_user.id,
                previous_content="",
                new_content=body,
                change_summary=f"Created {clean_path}",
            )
        )
    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=current_user.id,
        event_type="folder_created" if is_folder else "file_created",
        description=f"created folder {clean_path}" if is_folder else f"created {clean_path}",
        meta={"file_path": clean_path, "file_type": pf.file_type},
    )
    await db.commit()
    await db.refresh(pf)

    author_name = current_user.name or current_user.username or "Collaborator"
    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "folder_created" if is_folder else "file_created",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "file_path": pf.path,
            "file_type": pf.file_type,
            "revision": project.current_revision,
            "updated_by": author_name,
        },
    )
    return _serialize_file(pf, author_name)


@router.post("/folders", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(
    project_id: UUID,
    folder_in: FolderCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a persistent folder entry inside the project workspace."""
    return await create_file(
        project_id=project_id,
        file_in=FileCreate(path=folder_in.path, language="folder", content="", file_type="folder"),
        current_user=current_user,
        db=db,
    )


MAX_UPLOAD_BYTES = 1_048_576  # 1 MB limit for text source uploads
MAX_BINARY_UPLOAD_BYTES = 4 * 1024 * 1024  # 4 MB limit for binary image/asset uploads


@router.post("/files/upload", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    project_id: UUID,
    file: UploadFile = File(...),
    folder: Optional[str] = Form(default=None),
    path: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a UTF-8 source/text file or supported binary asset into a project directory."""
    project = await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    raw_name = (path or file.filename or "").strip()
    if folder and folder.strip() and not path:
        raw_name = f"{folder.strip().strip('/')}/{raw_name.lstrip('/')}"
    clean_path = validate_safe_relative_path(raw_name)

    raw_bytes = await file.read(MAX_BINARY_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_BINARY_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded file exceeds the 4 MB asset size limit.",
        )

    is_binary = False
    text_content = ""
    try:
        if b"\x00" in raw_bytes:
            raise UnicodeDecodeError("utf-8", raw_bytes, 0, 1, "null byte")
        text_content = raw_bytes.decode("utf-8")
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Uploaded source file exceeds the 1 MB file size limit.",
            )
        new_hash = compute_sha256(text_content)
        file_type = "text"
        storage_key = None
        mime_type = guess_mime_type(clean_path)
    except UnicodeDecodeError:
        allowed_bin = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".pdf")
        if not clean_path.lower().endswith(allowed_bin):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only UTF-8 source files or supported binary assets (images, fonts, PDF) can be uploaded.",
            )
        is_binary = True
        file_type = "binary"
        new_hash = compute_bytes_sha256(raw_bytes)
        storage_key = save_binary_asset(project_id, clean_path, raw_bytes)
        mime_type = guess_mime_type(clean_path)

    res = await db.execute(
        select(ProjectFile).where(
            ProjectFile.project_id == project_id,
            ProjectFile.path == clean_path,
        )
    )
    existing = res.scalar_one_or_none()
    if existing:
        previous_content = existing.content
        project.current_revision += 1
        existing.file_type = file_type
        existing.parent_dir = parent_dir_from_path(clean_path)
        existing.content = text_content
        existing.content_hash = new_hash
        existing.file_size = len(raw_bytes)
        existing.storage_path = storage_key
        existing.mime_type = mime_type
        existing.revision = project.current_revision
        existing.updated_by = current_user.id
        existing.last_modified_by = current_user.id
        pf = existing
        summary = f"Uploaded new version of {clean_path}"
    else:
        project.current_revision += 1
        previous_content = ""
        pf = ProjectFile(
            project_id=project_id,
            name=filename_from_path(clean_path),
            path=clean_path,
            parent_dir=parent_dir_from_path(clean_path),
            file_type=file_type,
            language="binary" if is_binary else _detect_language(clean_path),
            content=text_content,
            content_hash=new_hash,
            file_size=len(raw_bytes),
            storage_path=storage_key,
            mime_type=mime_type,
            revision=project.current_revision,
            updated_by=current_user.id,
            last_modified_by=current_user.id,
        )
        db.add(pf)
        await db.flush()
        summary = f"Uploaded {clean_path}"

    if not is_binary:
        db.add(
            FileSnapshot(
                file_id=pf.id,
                revision=pf.revision,
                text_content=text_content,
                version_hash=new_hash,
            )
        )
        db.add(
            SourceRevisionEvent(
                project_id=project_id,
                file_id=pf.id,
                revision=project.current_revision,
                updated_by=current_user.id,
                previous_content=previous_content,
                new_content=text_content,
                change_summary=summary,
            )
        )
    await db.commit()
    await db.refresh(pf)

    author_name = current_user.name or current_user.username or "Collaborator"
    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "file_created" if not existing else "revision_updated",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "file_path": pf.path,
            "file_type": pf.file_type,
            "revision": project.current_revision,
            "updated_by": author_name,
            "content_hash": new_hash,
        },
    )
    if not is_binary:
        await docker_debug_manager.on_source_document_updated(
            project_id=str(project_id),
            file_id=str(pf.id),
            file_path=pf.path,
            new_content=text_content,
            editor_user_id=str(current_user.id),
            editor_name=author_name,
        )
    return _serialize_file(pf, author_name)


@router.get("/files/{file_id}/raw")
async def get_raw_file(
    project_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Serve stored binary asset bytes or UTF-8 source text for asset preview/download."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.id == file_id)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    if pf.file_type == "folder":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot download a folder")
    if pf.file_type == "binary":
        data = read_binary_asset(pf.storage_path)
        if data is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored binary asset missing")
        return Response(content=data, media_type=pf.mime_type or guess_mime_type(pf.path))
    return Response(content=(pf.content or "").encode("utf-8"), media_type=pf.mime_type or "text/plain; charset=utf-8")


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
    return _serialize_file(pf)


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

    if (
        file_in.last_known_revision is not None
        and file_in.last_known_revision < pf.revision
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Stale revision ({file_in.last_known_revision} < {pf.revision}). Reload latest collaborative state before saving.",
        )

    raw_rename = file_in.new_path or file_in.path
    rename_target = validate_safe_relative_path(raw_rename) if raw_rename and raw_rename.strip() else ""
    renamed = bool(rename_target and rename_target != pf.path)
    if renamed:
        dup = await db.execute(
            select(ProjectFile).where(
                ProjectFile.project_id == project_id,
                ProjectFile.path == rename_target,
                ProjectFile.id != pf.id,
            )
        )
        if dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Another file already exists at the target path",
            )

    new_content = file_in.content if file_in.content is not None else pf.content
    new_hash = compute_sha256(new_content)
    content_changed = new_hash != pf.content_hash

    if not content_changed and not renamed:
        return _serialize_file(pf, current_user.name or current_user.username)

    previous_content = pf.content
    old_path = pf.path
    project.current_revision += 1

    if renamed:
        pf.path = rename_target
        pf.name = filename_from_path(rename_target)
        pf.parent_dir = parent_dir_from_path(rename_target)
        if pf.file_type == "binary":
            pf.storage_path = rename_stored_asset(project_id, pf.storage_path, rename_target)
        elif pf.file_type != "folder":
            pf.language = _detect_language(rename_target)
        else:
            # Rename nested children inside folder
            child_res = await db.execute(
                select(ProjectFile).where(
                    ProjectFile.project_id == project_id,
                    ProjectFile.path.like(f"{old_path}/%"),
                )
            )
            for child in child_res.scalars().all():
                suffix = child.path[len(old_path) + 1 :]
                new_child_path = f"{rename_target}/{suffix}"
                child.path = new_child_path
                child.parent_dir = parent_dir_from_path(new_child_path)
                if child.file_type == "binary":
                    child.storage_path = rename_stored_asset(project_id, child.storage_path, new_child_path)

    pf.content = new_content
    pf.content_hash = new_hash
    if pf.file_type != "binary":
        pf.file_size = 0 if pf.file_type == "folder" else len(new_content.encode("utf-8"))
    pf.revision = project.current_revision
    pf.updated_by = current_user.id
    pf.last_modified_by = current_user.id

    summary = file_in.change_summary or (
        f"Renamed {old_path} -> {pf.path}" if renamed and not content_changed else f"Modified {pf.path}"
    )

    db.add(
        FileSnapshot(
            file_id=pf.id,
            revision=pf.revision,
            text_content=new_content,
            version_hash=new_hash,
        )
    )
    db.add(
        SourceRevisionEvent(
            project_id=project_id,
            file_id=pf.id,
            revision=project.current_revision,
            updated_by=current_user.id,
            previous_content=previous_content,
            new_content=new_content,
            change_summary=summary,
        )
    )
    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=current_user.id,
        event_type="file_updated",
        description=summary.lower() if summary else f"updated {pf.path}",
        meta={"file_path": pf.path, "revision": project.current_revision},
    )
    await db.commit()
    await db.refresh(pf)

    author_name = current_user.name or current_user.username or "Collaborator"
    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "file_renamed" if renamed else "revision_updated",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "old_path": old_path if renamed else None,
            "file_path": pf.path,
            "revision": project.current_revision,
            "updated_by": author_name,
            "content_hash": new_hash,
        },
    )

    if content_changed and pf.file_type == "text":
        await docker_debug_manager.on_source_document_updated(
            project_id=str(project_id),
            file_id=str(pf.id),
            file_path=pf.path,
            new_content=new_content,
            editor_user_id=str(current_user.id),
            editor_name=author_name,
        )

    return _serialize_file(pf, author_name)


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

    deleted_path = pf.path
    deleted_type = pf.file_type or "text"
    if deleted_type == "folder":
        child_res = await db.execute(
            select(ProjectFile).where(
                ProjectFile.project_id == project_id,
                ProjectFile.path.like(f"{deleted_path}/%"),
            )
        )
        for child in child_res.scalars().all():
            delete_stored_asset(child.storage_path)
            await db.delete(child)
    else:
        delete_stored_asset(pf.storage_path)

    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=current_user.id,
        event_type="folder_deleted" if deleted_type == "folder" else "file_deleted",
        description=f"deleted folder {deleted_path}" if deleted_type == "folder" else f"deleted {deleted_path}",
        meta={"file_path": deleted_path, "file_type": deleted_type},
    )
    await db.delete(pf)
    await db.commit()

    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "folder_deleted" if deleted_type == "folder" else "file_deleted",
            "project_id": str(project_id),
            "file_id": str(file_id),
            "file_path": deleted_path,
            "file_type": deleted_type,
            "updated_by": current_user.name or current_user.username or "Collaborator",
        },
    )
    return None


@router.post("/diagnostics", response_model=DiagnosticsResponse)
async def check_project_diagnostics(
    project_id: UUID,
    req: DiagnosticsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run real syntax diagnostics (Python ast, JSON parser, Node --check) on the target file."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    files = res.scalars().all()

    targets = files
    if req.file_id:
        targets = [f for f in files if f.id == req.file_id]
    elif req.file_path:
        clean_req = validate_safe_relative_path(req.file_path)
        targets = [f for f in files if f.path == clean_req]

    diagnostics: list[DiagnosticItem] = []
    node_bin = shutil.which("node")

    for pf in targets:
        if pf.file_type != "text":
            continue
        src = req.content if (req.content is not None and len(targets) == 1) else (pf.content or "")
        lower = pf.path.lower()

        if lower.endswith(".py"):
            try:
                ast.parse(src, filename=pf.path)
            except SyntaxError as exc:
                diagnostics.append(
                    DiagnosticItem(
                        file_path=pf.path,
                        line=max(1, int(exc.lineno or 1)),
                        column=max(1, int(exc.offset or 1)),
                        severity="error",
                        message=str(exc.msg or "Python syntax error"),
                        source="python",
                    )
                )
        elif lower.endswith(".json"):
            try:
                if src.strip():
                    json.loads(src)
            except json.JSONDecodeError as exc:
                diagnostics.append(
                    DiagnosticItem(
                        file_path=pf.path,
                        line=max(1, int(exc.lineno or 1)),
                        column=max(1, int(exc.colno or 1)),
                        severity="error",
                        message=str(exc.msg or "Invalid JSON"),
                        source="json",
                    )
                )
        elif lower.endswith((".js", ".mjs", ".cjs")) and node_bin:
            tmp_dir = tempfile.mkdtemp(prefix="codesync_chk_")
            try:
                tmp_file = Path(tmp_dir) / Path(pf.path).name
                tmp_file.write_text(src, encoding="utf-8")
                proc = subprocess.run(
                    [node_bin, "--check", str(tmp_file)],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if proc.returncode != 0:
                    err_lines = (proc.stderr or proc.stdout or "").splitlines()
                    line_num = 1
                    msg_text = "SyntaxError"
                    for ln in err_lines:
                        if ":" in ln and str(tmp_file.name) in ln:
                            tail = ln.rsplit(":", 1)[-1].strip()
                            if tail.isdigit():
                                line_num = max(1, int(tail))
                        elif "SyntaxError" in ln or "Error:" in ln:
                            msg_text = ln.strip()
                            break
                    diagnostics.append(
                        DiagnosticItem(
                            file_path=pf.path,
                            line=line_num,
                            column=1,
                            severity="error",
                            message=msg_text,
                            source="node",
                        )
                    )
            except Exception:
                pass
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    return DiagnosticsResponse(diagnostics=diagnostics)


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
