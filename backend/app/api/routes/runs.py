"""
FastAPI REST and WebSocket endpoints for isolated Docker sandbox execution.
"""
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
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
