"""
FastAPI REST and WebSocket endpoints for isolated Docker & workspace sandbox execution.
"""
import asyncio
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, verify_project_access
from app.core.supabase_auth import provision_or_sync_user, verify_supabase_token
from app.db.database import AsyncSessionLocal, get_db
from app.execution.container_runner import container_runner
from app.execution.run_models import ProjectRun, RunResponse, RunStartRequest
from app.execution.run_service import (
    get_run_status,
    list_project_runs,
    start_project_run,
    stop_project_run,
)
from app.execution.sandbox_manager import is_docker_available
from app.execution.workspace_runner import workspace_terminal_manager
from app.models.file import ProjectFile
from app.models.user import MemberRole, User

router = APIRouter(tags=["Docker Execution Sandbox"])
ws_router = APIRouter(tags=["Docker Execution WebSocket"])


@router.get("/runs/runtime-status")
async def runtime_status(current_user: User = Depends(get_current_user)):
    """Report Docker daemon availability and supported sandbox runtimes."""
    docker_ok, message = is_docker_available()
    return {
        "docker_available": docker_ok,
        "message": message,
        "supported_languages": ["nodejs", "javascript"],
    }


@router.post(
    "/projects/{project_id}/runs",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_run(
    project_id: UUID,
    req: RunStartRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Start a new sandboxed code execution run for a project."""
    return await start_project_run(project_id, req, current_user, db)


@router.get("/projects/{project_id}/runs", response_model=List[RunResponse])
async def get_project_runs(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List recent execution history for an authorized project member."""
    return await list_project_runs(project_id, current_user, db)


@router.get("/runs/{run_id}", response_model=RunResponse)
async def fetch_run_status(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve execution status for a specific run."""
    return await get_run_status(run_id, current_user, db)


@router.post("/runs/{run_id}/stop", response_model=RunResponse)
async def stop_run_endpoint(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stop a running sandboxed execution and remove its container."""
    return await stop_project_run(run_id, current_user, db)


class TerminalExecRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None
    timeout_seconds: int = Field(default=30, ge=1, le=120)


class TerminalExecResponse(BaseModel):
    session_id: str
    stdout: str
    stderr: str
    exit_code: int
    cwd: str
    timed_out: bool
    stopped: bool
    duration_ms: float


@router.post("/projects/{project_id}/terminal/exec", response_model=TerminalExecResponse)
async def execute_workspace_command(
    project_id: UUID,
    req: TerminalExecRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Execute a command inside the isolated project workspace directory."""
    await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    files = f_res.scalars().all()
    sess_key = req.session_id or f"{project_id}:{current_user.id}"
    sess = workspace_terminal_manager.get_or_create_session(
        session_id=sess_key,
        project_id=str(project_id),
        user_id=str(current_user.id),
        files=files,
    )
    res = await workspace_terminal_manager.execute_command(
        sess=sess,
        command=req.command,
        timeout_seconds=req.timeout_seconds,
    )
    return TerminalExecResponse(session_id=sess.session_id, **res)


@router.post("/projects/{project_id}/terminal/stop")
async def stop_workspace_command(
    project_id: UUID,
    session_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)
    sess_key = session_id or f"{project_id}:{current_user.id}"
    stopped = await workspace_terminal_manager.stop_session(sess_key)
    return {"session_id": sess_key, "stopped": stopped}


@ws_router.websocket("/ws/projects/{project_id}/terminal")
async def workspace_terminal_ws(
    websocket: WebSocket,
    project_id: UUID,
    token: str = Query(default=""),
):
    """Interactive sandboxed project terminal streaming stdout, stderr, cwd, and exit codes."""
    if not token:
        await websocket.close(code=4401)
        return

    try:
        identity = await verify_supabase_token(token)
        async with AsyncSessionLocal() as db:
            user = await provision_or_sync_user(identity, db)
            await verify_project_access(project_id, user, db, MemberRole.EDITOR)
            f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
            files = f_res.scalars().all()
    except HTTPException as exc:
        await websocket.close(code=4401 if exc.status_code == 401 else 4403)
        return
    except Exception:
        await websocket.close(code=4403)
        return

    session_key = f"ws:{project_id}:{user.id}:{id(websocket)}"
    sess = workspace_terminal_manager.get_or_create_session(
        session_id=session_key,
        project_id=str(project_id),
        user_id=str(user.id),
        files=files,
    )

    await websocket.accept()
    await websocket.send_json({"type": "ready", "session_id": session_key, "cwd": "/workspace"})
    running_task: Optional[asyncio.Task] = None

    async def _ws_emit(payload: dict) -> None:
        await websocket.send_json(payload)

    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            mtype = str(msg.get("type") or "")

            if mtype == "ping":
                await websocket.send_json({"type": "pong", "ts": msg.get("ts")})
                continue

            if mtype == "stop":
                await workspace_terminal_manager.stop_session(session_key)
                continue

            if mtype == "exec":
                cmd = str(msg.get("command") or "").strip()
                timeout_s = int(msg.get("timeout_seconds") or 45)
                if running_task and not running_task.done():
                    await websocket.send_json({
                        "type": "stderr",
                        "data": "A process is already running in this terminal. Stop it before starting another command.\n",
                    })
                    continue

                async def _run_cmd() -> None:
                    async with AsyncSessionLocal() as fresh_db:
                        f_res2 = await fresh_db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
                        latest_files = f_res2.scalars().all()
                    workspace_terminal_manager.get_or_create_session(
                        session_id=session_key,
                        project_id=str(project_id),
                        user_id=str(user.id),
                        files=latest_files,
                    )
                    res = await workspace_terminal_manager.execute_command(
                        sess=sess,
                        command=cmd,
                        timeout_seconds=timeout_s,
                        emit=_ws_emit,
                    )
                    try:
                        await websocket.send_json({"type": "exit", **res})
                    except Exception:
                        pass

                running_task = asyncio.create_task(_run_cmd())
    except WebSocketDisconnect:
        pass
    finally:
        if running_task and not running_task.done():
            await workspace_terminal_manager.stop_session(session_key)
        workspace_terminal_manager.close_session(session_key)


@ws_router.websocket("/ws/runs/{run_id}")
async def stream_run_output(
    websocket: WebSocket,
    run_id: UUID,
    token: str = Query(default=""),
):
    """Authenticated WebSocket channel streaming live stdout/stderr and status events."""
    if not token:
        await websocket.close(code=4401)
        return

    try:
        identity = await verify_supabase_token(token)
        async with AsyncSessionLocal() as db:
            user = await provision_or_sync_user(identity, db)
            res = await db.execute(select(ProjectRun).where(ProjectRun.id == run_id))
            run = res.scalar_one_or_none()
            if not run:
                await websocket.close(code=4404)
                return
            await verify_project_access(run.project_id, user, db, MemberRole.VIEWER)
            run_snapshot = run
    except Exception:
        await websocket.close(code=4403)
        return

    await container_runner.subscribe(run_id, websocket)
    if run_id not in container_runner.runs:
        try:
            await websocket.send_json(
                {
                    "type": "status",
                    "run_id": str(run_id),
                    "status": run_snapshot.status,
                    "exit_code": run_snapshot.exit_code,
                    "error": run_snapshot.error_message,
                }
            )
        except Exception:
            pass

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        container_runner.unsubscribe(run_id, websocket)
