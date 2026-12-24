"""
Collaborative Yjs-Synchronized File Operations for CodeSync AI Agent.

Mandatory Rules Enforced:
1. Never writes directly to disk bypassing PostgreSQL + Yjs CRDT synchronization.
2. Enforces project ownership / Editor permissions via `verify_project_access`.
3. Prevents path traversal via `validate_safe_relative_path`.
4. Detects concurrent collaborator edits (hash / live Yjs doc check) before overwriting.
5. Broadcasts real-time Yjs binary updates + Explorer events + revision divergence alerts
   without disconnecting any collaborator WebSocket or debugger session.
"""
from __future__ import annotations

import difflib
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.project_context import AiFileChangeRecord, is_excluded_ai_path, redact_secrets_for_ai
from app.api.deps import verify_project_access
from app.debugging.docker_debug_manager import docker_debug_manager
from app.execution.runtime_registry import detect_language_from_path
from app.execution.sandbox_manager import validate_safe_relative_path
from app.models.file import FileSnapshot, ProjectFile
from app.models.revision import SourceRevisionEvent
from app.models.user import MemberRole, User
from app.services.collab_manager import collab_manager
from app.services.workspace_events import record_activity


def _sha256(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def compute_unified_diff(old_text: str, new_text: str, path: str) -> str:
    lines = list(
        difflib.unified_diff(
            (old_text or "").splitlines(keepends=True),
            (new_text or "").splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            n=3,
        )
    )
    return "".join(lines)[:8000]


def _parent_dir(path: str) -> str:
    p = Path(path).parent.as_posix()
    return "" if p == "." else p


async def ai_list_files(project_id: UUID, user: User, db: AsyncSession) -> List[Dict[str, Any]]:
    await verify_project_access(project_id, user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id).order_by(ProjectFile.path.asc())
    )
    rows = res.scalars().all()
    return [
        {
            "id": str(f.id),
            "path": f.path,
            "file_type": f.file_type or "text",
            "language": f.language,
            "size": f.file_size or 0,
            "revision": f.revision,
            "content_hash": f.content_hash,
        }
        for f in rows
        if not is_excluded_ai_path(f.path)
    ]


async def ai_read_file(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    path: str,
) -> Dict[str, Any]:
    await verify_project_access(project_id, user, db, MemberRole.VIEWER)
    clean = validate_safe_relative_path(path)
    if is_excluded_ai_path(clean):
        return {"ok": False, "error": f"Access to sensitive or excluded file '{clean}' is blocked."}
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        return {"ok": False, "error": f"File '{clean}' not found."}
    if (pf.file_type or "text") == "folder":
        return {"ok": False, "error": f"'{clean}' is a directory."}
    if (pf.file_type or "text") == "binary":
        return {"ok": False, "error": f"'{clean}' is a binary asset."}

    # Prefer live Yjs CRDT text if collaborators are actively editing
    room_id = f"{project_id}:{pf.id}"
    live_text = collab_manager.get_doc_text(room_id)
    content = live_text if live_text is not None else (pf.content or "")
    safe_content = redact_secrets_for_ai(content)
    return {
        "ok": True,
        "file_id": str(pf.id),
        "path": pf.path,
        "content": safe_content,
        "content_hash": _sha256(content),
        "revision": pf.revision,
    }


async def ai_create_directory(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    path: str,
) -> Dict[str, Any]:
    project = await verify_project_access(project_id, user, db, MemberRole.EDITOR)
    clean = validate_safe_relative_path(path)
    if is_excluded_ai_path(clean):
        return {"ok": False, "error": f"Modifying sensitive or excluded file '{clean}' is blocked."}.rstrip("/")
    existing = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean)
    )
    if existing.scalar_one_or_none():
        return {"ok": True, "path": clean, "already_exists": True}

    project.current_revision += 1
    pf = ProjectFile(
        project_id=project_id,
        name=Path(clean).name,
        path=clean,
        parent_dir=_parent_dir(clean),
        file_type="folder",
        language="folder",
        content="",
        content_hash=_sha256(""),
        file_size=0,
        revision=project.current_revision,
        updated_by=user.id,
        last_modified_by=user.id,
    )
    db.add(pf)
    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=user.id,
        event_type="folder_created",
        description=f"Gemini created folder {clean}",
        meta={"file_path": clean, "source": "gemini_ai"},
    )
    await db.commit()
    await db.refresh(pf)

    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "folder_created",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "file_path": pf.path,
            "file_type": "folder",
            "revision": project.current_revision,
            "updated_by": f"Gemini AI ({user.name or user.username})",
        },
    )
    return {"ok": True, "file_id": str(pf.id), "path": pf.path}


async def ai_create_or_update_file(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    *,
    path: str,
    content: str,
    expected_hash: Optional[str] = None,
    summary: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Create or update a file inside the collaborative Yjs + PostgreSQL project store.
    If the file already exists and `expected_hash` mismatches current content (or live Yjs text),
    reports a conflict rather than blindly clobbering concurrent human edits.
    """
    project = await verify_project_access(project_id, user, db, MemberRole.EDITOR)
    clean = validate_safe_relative_path(path)
    if is_excluded_ai_path(clean):
        return {"ok": False, "error": f"Modifying sensitive or excluded file '{clean}' is blocked."}
    lang = str(detect_language_from_path(clean).get("monaco_language") or "plaintext")

    # Ensure parent folders exist cleanly
    parts = Path(clean).parts[:-1]
    acc = ""
    for part in parts:
        acc = f"{acc}/{part}" if acc else part
        await ai_create_directory(project_id, user, db, acc)

    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean)
    )
    pf = res.scalar_one_or_none()
    new_hash = _sha256(content)
    actor_label = f"Gemini AI ({user.name or user.username or 'Collaborator'})"

    if pf is None:
        project.current_revision += 1
        pf = ProjectFile(
            project_id=project_id,
            name=Path(clean).name,
            path=clean,
            parent_dir=_parent_dir(clean),
            file_type="text",
            language=lang,
            content=content,
            content_hash=new_hash,
            file_size=len(content.encode("utf-8")),
            revision=project.current_revision,
            updated_by=user.id,
            last_modified_by=user.id,
        )
        db.add(pf)
        await db.flush()
        db.add(FileSnapshot(file_id=pf.id, revision=pf.revision, text_content=content, version_hash=new_hash))
        db.add(
            SourceRevisionEvent(
                project_id=project_id,
                file_id=pf.id,
                revision=project.current_revision,
                updated_by=user.id,
                previous_content="",
                new_content=content,
                change_summary=summary or f"Gemini created {clean}",
            )
        )
        await record_activity(
            db,
            project_id=project_id,
            actor_user_id=user.id,
            event_type="file_created",
            description=f"Gemini created {clean}",
            meta={"file_path": clean, "source": "gemini_ai"},
        )
        await db.commit()
        await db.refresh(pf)

        room_id = f"{project_id}:{pf.id}"
        await collab_manager.apply_server_text_update(room_id, content)
        await collab_manager.broadcast_project_event(
            str(project_id),
            {
                "type": "file_created",
                "project_id": str(project_id),
                "file_id": str(pf.id),
                "file_path": pf.path,
                "file_type": "text",
                "revision": project.current_revision,
                "updated_by": actor_label,
            },
        )
        return {
            "ok": True,
            "action": "created",
            "file_id": str(pf.id),
            "path": pf.path,
            "revision": project.current_revision,
            "content_hash": new_hash,
            "previous_content": None,
            "diff_preview": compute_unified_diff("", content, pf.path),
        }

    # Existing file: check live Yjs buffer & expected_hash for concurrent collaborator edits
    if (pf.file_type or "text") == "folder":
        return {"ok": False, "error": f"'{clean}' is a directory."}

    room_id = f"{project_id}:{pf.id}"
    live_text = collab_manager.get_doc_text(room_id)
    current_text = live_text if live_text is not None else (pf.content or "")
    current_hash = _sha256(current_text)

    if expected_hash and expected_hash != current_hash:
        return {
            "ok": False,
            "conflict": True,
            "path": clean,
            "current_hash": current_hash,
            "error": (
                f"Concurrent modification detected on '{clean}'. "
                "Re-read the latest file content before applying AI edits."
            ),
        }

    project.current_revision += 1
    pf.content = content
    pf.content_hash = new_hash
    pf.file_size = len(content.encode("utf-8"))
    pf.language = lang
    pf.revision = project.current_revision
    pf.updated_by = user.id
    pf.last_modified_by = user.id

    db.add(FileSnapshot(file_id=pf.id, revision=pf.revision, text_content=content, version_hash=new_hash))
    db.add(
        SourceRevisionEvent(
            project_id=project_id,
            file_id=pf.id,
            revision=project.current_revision,
            updated_by=user.id,
            previous_content=current_text,
            new_content=content,
            change_summary=summary or f"Gemini updated {clean}",
        )
    )
    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=user.id,
        event_type="file_updated",
        description=f"Gemini updated {clean}",
        meta={"file_path": clean, "revision": project.current_revision, "source": "gemini_ai"},
    )
    await db.commit()
    await db.refresh(pf)

    await collab_manager.apply_server_text_update(room_id, content)
    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "revision_updated",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "file_path": pf.path,
            "revision": project.current_revision,
            "updated_by": actor_label,
            "content_hash": new_hash,
        },
    )
    await docker_debug_manager.on_source_document_updated(
        project_id=str(project_id),
        file_id=str(pf.id),
        file_path=pf.path,
        new_content=content,
        editor_user_id=str(user.id),
        editor_name=actor_label,
    )
    return {
        "ok": True,
        "action": "updated",
        "file_id": str(pf.id),
        "path": pf.path,
        "revision": project.current_revision,
        "content_hash": new_hash,
        "previous_content": current_text,
        "diff_preview": compute_unified_diff(current_text, content, pf.path),
    }


async def ai_delete_file(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    path: str,
) -> Dict[str, Any]:
    await verify_project_access(project_id, user, db, MemberRole.EDITOR)
    clean = validate_safe_relative_path(path)
    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        return {"ok": False, "error": f"File '{clean}' not found."}

    fid = str(pf.id)
    await db.delete(pf)
    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=user.id,
        event_type="file_deleted",
        description=f"Gemini deleted {clean}",
        meta={"file_path": clean, "source": "gemini_ai"},
    )
    await db.commit()

    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "file_deleted",
            "project_id": str(project_id),
            "file_id": fid,
            "file_path": clean,
            "updated_by": f"Gemini AI ({user.name or user.username})",
        },
    )
    return {"ok": True, "action": "deleted", "path": clean}


async def ai_search_project(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    query: str,
) -> List[Dict[str, Any]]:
    await verify_project_access(project_id, user, db, MemberRole.VIEWER)
    q = (query or "").strip().lower()
    if not q:
        return []
    res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    matches: List[Dict[str, Any]] = []
    for pf in res.scalars().all():
        if (pf.file_type or "text") != "text" or is_excluded_ai_path(pf.path):
            continue
        room_id = f"{project_id}:{pf.id}"
        text = collab_manager.get_doc_text(room_id) or pf.content or ""
        for idx, line in enumerate(text.splitlines(), start=1):
            if q in line.lower():
                matches.append({"path": pf.path, "line": idx, "snippet": redact_secrets_for_ai(line.strip()[:160])})
                if len(matches) >= 30:
                    return matches
    return matches


async def ai_find_references(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    symbol: str,
) -> List[Dict[str, Any]]:
    await verify_project_access(project_id, user, db, MemberRole.VIEWER)
    sym = (symbol or "").strip()
    if not sym:
        return []
    pattern = re.compile(rf"\b{re.escape(sym)}\b")
    res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    refs: List[Dict[str, Any]] = []
    for pf in res.scalars().all():
        if (pf.file_type or "text") != "text" or is_excluded_ai_path(pf.path):
            continue
        room_id = f"{project_id}:{pf.id}"
        text = collab_manager.get_doc_text(room_id) or pf.content or ""
        for idx, line in enumerate(text.splitlines(), start=1):
            if pattern.search(line):
                refs.append({"path": pf.path, "line": idx, "snippet": redact_secrets_for_ai(line.strip()[:160])})
                if len(refs) >= 40:
                    return refs
    return refs


async def ai_rename_file(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    *,
    old_path: str,
    new_path: str,
) -> Dict[str, Any]:
    await verify_project_access(project_id, user, db, MemberRole.EDITOR)
    clean_old = validate_safe_relative_path(old_path)
    clean_new = validate_safe_relative_path(new_path)
    if is_excluded_ai_path(clean_old) or is_excluded_ai_path(clean_new):
        return {"ok": False, "error": "Cannot rename sensitive or excluded files."}

    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean_old)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        return {"ok": False, "error": f"File '{clean_old}' not found."}

    existing_new = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean_new)
    )
    if existing_new.scalar_one_or_none():
        return {"ok": False, "error": f"Target path '{clean_new}' already exists."}

    parts = Path(clean_new).parts[:-1]
    acc = ""
    for part in parts:
        acc = f"{acc}/{part}" if acc else part
        await ai_create_directory(project_id, user, db, acc)

    pf.path = clean_new
    pf.name = Path(clean_new).name
    pf.parent_dir = _parent_dir(clean_new)
    pf.language = str(detect_language_from_path(clean_new).get("monaco_language") or pf.language or "plaintext")
    pf.updated_by = user.id
    pf.last_modified_by = user.id

    await record_activity(
        db,
        project_id=project_id,
        actor_user_id=user.id,
        event_type="file_renamed",
        description=f"Gemini renamed {clean_old} -> {clean_new}",
        meta={"old_path": clean_old, "new_path": clean_new, "source": "gemini_ai"},
    )
    await db.commit()
    await db.refresh(pf)

    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "file_renamed",
            "project_id": str(project_id),
            "file_id": str(pf.id),
            "old_path": clean_old,
            "file_path": clean_new,
            "updated_by": f"Gemini AI ({user.name or user.username})",
        },
    )
    return {"ok": True, "action": "renamed", "old_path": clean_old, "path": clean_new, "file_id": str(pf.id)}


async def ai_apply_patch(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    *,
    path: str,
    search_block: str,
    replace_block: str,
    expected_hash: Optional[str] = None,
    summary: Optional[str] = None,
) -> Dict[str, Any]:
    await verify_project_access(project_id, user, db, MemberRole.EDITOR)
    clean = validate_safe_relative_path(path)
    if is_excluded_ai_path(clean):
        return {"ok": False, "error": f"Patching sensitive or excluded file '{clean}' is blocked."}

    res = await db.execute(
        select(ProjectFile).where(ProjectFile.project_id == project_id, ProjectFile.path == clean)
    )
    pf = res.scalar_one_or_none()
    if not pf:
        return {"ok": False, "error": f"File '{clean}' not found."}

    room_id = f"{project_id}:{pf.id}"
    live_text = collab_manager.get_doc_text(room_id)
    current_text = live_text if live_text is not None else (pf.content or "")
    if not search_block or search_block not in current_text:
        return {"ok": False, "error": f"Target search block not found in '{clean}'."}

    updated_text = current_text.replace(search_block, replace_block, 1)
    return await ai_create_or_update_file(
        project_id,
        user,
        db,
        path=clean,
        content=updated_text,
        expected_hash=expected_hash or _sha256(current_text),
        summary=summary or f"Gemini patched {clean}",
    )


async def ai_revert_file_change(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    record: AiFileChangeRecord,
) -> Dict[str, Any]:
    """Revert a single AI file change (delete newly created file, restore previous content, or undo rename)."""
    if record.reverted:
        return {"ok": False, "error": "Change was already reverted."}

    if record.action == "created":
        res = await ai_delete_file(project_id, user, db, record.path)
    elif record.action == "renamed" and record.previous_path:
        res = await ai_rename_file(project_id, user, db, old_path=record.path, new_path=record.previous_path)
    elif record.previous_content is not None:
        res = await ai_create_or_update_file(
            project_id,
            user,
            db,
            path=record.path,
            content=record.previous_content,
            summary=f"Revert AI edit on {record.path}",
        )
    else:
        return {"ok": False, "error": "No previous state available to revert."}

    if res.get("ok"):
        record.reverted = True
    return {"ok": bool(res.get("ok")), "change_id": record.change_id, "path": record.path, **res}
