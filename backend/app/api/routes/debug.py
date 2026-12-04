"""
Isolated Python Execution, Debugging Controls, and Source-Revision Divergence API routes.
"""
import json
from datetime import datetime, timezone
from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.deps import get_current_user, verify_project_access
from app.models.user import User, MemberRole
from app.models.project import Project
from app.models.file import ProjectFile
from app.models.debug_session import DebugSession, DebugStatus
from app.models.revision import SourceRevisionEvent
from app.schemas.debug_session import (
    DebugSessionStart,
    DebugSessionResponse,
    DebugEvaluateRequest,
    BreakpointsUpdate,
    CodeChangeCheckResponse,
    RunCodeRequest,
    RunCodeResponse,
)
from app.services.debugger_service import run_python_isolated, debug_manager
from app.services.collab_manager import collab_manager

router = APIRouter(tags=["Execution & Debugging"])


def _serialize_session(ds: DebugSession, file_path: str | None = None, started_by_name: str | None = None) -> DebugSessionResponse:
    try:
        variables = json.loads(ds.variables_json or "{}")
    except Exception:
        variables = {}
    try:
        call_stack = json.loads(ds.call_stack_json or "[]")
    except Exception:
        call_stack = []
    try:
        breakpoints = json.loads(ds.breakpoints_json or "[]")
    except Exception:
        breakpoints = []

    return DebugSessionResponse(
        id=ds.id,
        session_code=ds.session_code,
        project_id=ds.project_id,
        file_id=ds.file_id,
        file_path=file_path or (ds.file.path if getattr(ds, "file", None) else None),
        user_id=ds.user_id,
        started_by_name=started_by_name or ((ds.user.name or ds.user.username) if getattr(ds, "user", None) else None),
        source_hash=ds.source_hash,
        source_revision=ds.source_revision,
        status=ds.status,
        process_id=ds.process_id,
        current_line=ds.current_line,
        output=ds.output,
        variables=variables,
        call_stack=call_stack,
        breakpoints=breakpoints,
        started_at=ds.started_at,
        ended_at=ds.ended_at,
    )


async def _sync_live_to_db(ds: DebugSession, live, db: AsyncSession) -> None:
    if not live:
        return
    ds.status = live.status
    ds.current_line = live.current_line
    ds.output = "\n".join(live.output_lines)
    ds.variables_json = json.dumps(live.variables)
    ds.call_stack_json = json.dumps(live.call_stack)
    ds.breakpoints_json = json.dumps(live.breakpoints)
    if live.status in (DebugStatus.COMPLETED, DebugStatus.STOPPED, DebugStatus.ERROR):
        ds.ended_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(ds)


@router.post("/projects/{project_id}/run", response_model=RunCodeResponse)
async def run_project_file(
    project_id: UUID,
    req: RunCodeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Execute a Python file in an isolated temporary subprocess with timeout."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    files = files_res.scalars().all()
    target = next((f for f in files if f.id == req.file_id), None)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target file not found")
    if target.path.lower().endswith((".md", ".markdown", ".mdx", ".txt", ".rst")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This file is documentation and cannot be executed.",
        )
    if not target.path.lower().endswith(".py"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Python (.py) execution is supported by the isolated runner.",
        )

    text_files = [(f.path, f.content) for f in files if (getattr(f, "file_type", "text") or "text") == "text"]
    result = await run_python_isolated(text_files, target.path)
    return RunCodeResponse(**result)


@router.get("/projects/{project_id}/debug-sessions", response_model=List[DebugSessionResponse])
async def list_debug_sessions(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(DebugSession)
        .options(selectinload(DebugSession.file), selectinload(DebugSession.user))
        .where(DebugSession.project_id == project_id)
        .order_by(DebugSession.started_at.desc())
        .limit(20)
    )
    return [_serialize_session(ds) for ds in res.scalars().all()]


@router.post("/projects/{project_id}/debug-sessions", response_model=DebugSessionResponse, status_code=status.HTTP_201_CREATED)
async def start_debug_session(
    project_id: UUID,
    req: DebugSessionStart,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Start a real isolated Python debug session recording current source revision & hash."""
    project = await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    files = files_res.scalars().all()
    target = next((f for f in files if f.id == req.file_id), None)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target file not found")
    if not target.path.lower().endswith(".py"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Python (.py) debugging is supported.",
        )

    count_res = await db.execute(select(func.count(DebugSession.id)))
    total = (count_res.scalar() or 0) + 1
    session_code = f"DS-{total:03d}"

    ds = DebugSession(
        session_code=session_code,
        project_id=project_id,
        file_id=target.id,
        user_id=current_user.id,
        source_hash=target.content_hash,
        source_revision=target.revision,
        status=DebugStatus.RUNNING,
        breakpoints_json=json.dumps(req.breakpoints),
    )
    db.add(ds)
    await db.flush()

    text_files = [(f.path, f.content) for f in files if (getattr(f, "file_type", "text") or "text") == "text"]
    live = await debug_manager.start_session(
        session_id=ds.id,
        files=text_files,
        entry_path=target.path,
        breakpoints=req.breakpoints,
    )
    ds.process_id = live.proc.pid
    await _sync_live_to_db(ds, live, db)

    await collab_manager.broadcast_project_event(
        str(project_id),
        {
            "type": "debug_session_started",
            "session_id": str(ds.id),
            "session_code": ds.session_code,
            "started_by": current_user.name or current_user.username,
            "source_revision": ds.source_revision,
        },
    )

    return _serialize_session(ds, file_path=target.path, started_by_name=current_user.name or current_user.username)


async def _get_session_with_access(
    session_id: UUID,
    current_user: User,
    db: AsyncSession,
    min_role: MemberRole = MemberRole.VIEWER,
) -> DebugSession:
    res = await db.execute(
        select(DebugSession)
        .options(selectinload(DebugSession.file), selectinload(DebugSession.user))
        .where(DebugSession.id == session_id)
    )
    ds = res.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Debug session not found")
    await verify_project_access(ds.project_id, current_user, db, min_role)
    return ds


@router.get("/debug-sessions/{session_id}", response_model=DebugSessionResponse)
async def get_debug_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ds = await _get_session_with_access(session_id, current_user, db, MemberRole.VIEWER)
    live = debug_manager.processes.get(ds.id)
    if live:
        await _sync_live_to_db(ds, live, db)
    return _serialize_session(ds)


async def _run_debug_action(
    session_id: UUID,
    action: str,
    current_user: User,
    db: AsyncSession,
    **kwargs,
) -> DebugSessionResponse:
    ds = await _get_session_with_access(session_id, current_user, db, MemberRole.EDITOR)
    live = await debug_manager.send_action(ds.id, action, **kwargs)
    if live:
        await _sync_live_to_db(ds, live, db)
    elif action == "stop":
        ds.status = DebugStatus.STOPPED
        ds.ended_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(ds)
    return _serialize_session(ds)


@router.post("/debug-sessions/{session_id}/continue", response_model=DebugSessionResponse)
async def debug_continue(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "continue", current_user, db)


@router.post("/debug-sessions/{session_id}/pause", response_model=DebugSessionResponse)
async def debug_pause(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "pause", current_user, db)


@router.post("/debug-sessions/{session_id}/stop", response_model=DebugSessionResponse)
async def debug_stop(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "stop", current_user, db)


@router.post("/debug-sessions/{session_id}/step-over", response_model=DebugSessionResponse)
async def debug_step_over(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "step_over", current_user, db)


@router.post("/debug-sessions/{session_id}/step-into", response_model=DebugSessionResponse)
async def debug_step_into(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "step_into", current_user, db)


@router.post("/debug-sessions/{session_id}/step-out", response_model=DebugSessionResponse)
async def debug_step_out(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "step_out", current_user, db)


@router.post("/debug-sessions/{session_id}/evaluate", response_model=DebugSessionResponse)
async def debug_evaluate(
    session_id: UUID,
    req: DebugEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _run_debug_action(session_id, "evaluate", current_user, db, expression=req.expression)


@router.post("/debug-sessions/{session_id}/breakpoints", response_model=DebugSessionResponse)
async def debug_update_breakpoints(
    session_id: UUID,
    req: BreakpointsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ds = await _get_session_with_access(session_id, current_user, db, MemberRole.EDITOR)
    ds.breakpoints_json = json.dumps(req.breakpoints)
    live = await debug_manager.send_action(ds.id, "set_breakpoints", breakpoints=req.breakpoints)
    if live:
        live.breakpoints = list(req.breakpoints)
        await _sync_live_to_db(ds, live, db)
    else:
        await db.commit()
        await db.refresh(ds)
    return _serialize_session(ds)


@router.post("/debug-sessions/{session_id}/restart", response_model=DebugSessionResponse)
async def debug_restart(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stop the stale debug process and launch a fresh debug session on the latest shared source."""
    old_ds = await _get_session_with_access(session_id, current_user, db, MemberRole.EDITOR)
    await debug_manager.cleanup_session(old_ds.id)
    old_ds.status = DebugStatus.STOPPED
    old_ds.ended_at = datetime.now(timezone.utc)
    await db.commit()

    try:
        bps = json.loads(old_ds.breakpoints_json or "[]")
    except Exception:
        bps = []

    return await start_debug_session(
        project_id=old_ds.project_id,
        req=DebugSessionStart(file_id=old_ds.file_id, breakpoints=bps),
        current_user=current_user,
        db=db,
    )


@router.get("/debug-sessions/{session_id}/revision-status", response_model=CodeChangeCheckResponse)
async def check_debug_revision_status(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Detect whether the shared source has diverged from the snapshot used to start the debug session."""
    ds = await _get_session_with_access(session_id, current_user, db, MemberRole.VIEWER)
    file_res = await db.execute(select(ProjectFile).where(ProjectFile.id == ds.file_id))
    pf = file_res.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source file not found")

    proj_res = await db.execute(select(Project).where(Project.id == ds.project_id))
    project = proj_res.scalar_one_or_none()
    current_rev = max(pf.revision, project.current_revision if project else pf.revision)

    is_stale = (pf.content_hash != ds.source_hash) or (current_rev > ds.source_revision)
    latest_author = None
    modified_path = pf.path
    if pf.content_hash == ds.source_hash and project and project.current_revision > ds.source_revision:
        rev_res = await db.execute(
            select(SourceRevisionEvent)
            .options(selectinload(SourceRevisionEvent.file), selectinload(SourceRevisionEvent.author))
            .where(
                SourceRevisionEvent.project_id == ds.project_id,
                SourceRevisionEvent.revision > ds.source_revision,
            )
            .order_by(SourceRevisionEvent.revision.desc(), SourceRevisionEvent.created_at.desc())
            .limit(1)
        )
        latest_ev = rev_res.scalar_one_or_none()
        if latest_ev:
            if latest_ev.file:
                modified_path = latest_ev.file.path
            if latest_ev.author:
                latest_author = latest_ev.author.name or latest_ev.author.username

    if not latest_author and pf.last_modified_by:
        u_res = await db.execute(select(User).where(User.id == pf.last_modified_by))
        u = u_res.scalar_one_or_none()
        if u:
            latest_author = u.name or u.username

    msg = (
        f"The shared source code has changed (Rev {current_rev}) while debug session {ds.session_code} (Rev {ds.source_revision}) is active."
        if is_stale
        else "Debug session is synchronized with the latest shared source."
    )
    return CodeChangeCheckResponse(
        is_stale=is_stale,
        current_hash=pf.content_hash,
        session_hash=ds.source_hash,
        current_revision=current_rev,
        session_revision=ds.source_revision,
        latest_updated_by=latest_author,
        modified_file_path=modified_path,
        message=msg,
    )
