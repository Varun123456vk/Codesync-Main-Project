"""
FastAPI routes and WebSocket endpoint for CodeSync's Gemini AI Development Agent.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, verify_project_access
from app.ai.agent import (
    apply_proposal_decision,
    create_ai_task,
    get_ai_task,
    pause_ai_task,
    resume_ai_task,
    revert_ai_change,
    run_chat_assistant,
    run_development_agent,
    stop_ai_task,
)
from app.ai.gemini_client import (
    GeminiCancelledError,
    GeminiIntegrationError,
    get_user_usage,
)
from app.ai.planner import generate_architecture_plan
from app.ai.project_context import get_project_ai_context
from app.core.config import settings
from app.core.supabase_auth import provision_or_sync_user, verify_supabase_token
from app.db.database import AsyncSessionLocal, get_db
from app.models.user import MemberRole, User

router = APIRouter(prefix="/ai", tags=["AI Development Agent"])
ws_router = APIRouter(tags=["AI Development WebSocket"])

_background_tasks: Dict[str, asyncio.Task[Any]] = {}


class AiChatRequest(BaseModel):
    project_id: UUID
    prompt: str = Field(..., min_length=1, max_length=12000)
    attached_files: Optional[List[str]] = None


class AiPlanRequest(BaseModel):
    project_id: UUID
    prompt: str = Field(..., min_length=3, max_length=12000)


class AiGenerateRequest(BaseModel):
    project_id: UUID
    prompt: str = Field(..., min_length=3, max_length=12000)
    control_mode: Literal["autonomous", "interactive"] = "autonomous"
    target_mode: Literal["cloud", "local"] = "cloud"
    include_plan: bool = True
    async_run: bool = False
    attached_files: Optional[List[str]] = None


class AiContinueRequest(BaseModel):
    project_id: UUID
    prompt: str = Field(..., min_length=1, max_length=12000)
    control_mode: Literal["autonomous", "interactive"] = "autonomous"
    target_mode: Literal["cloud", "local"] = "cloud"
    async_run: bool = False
    attached_files: Optional[List[str]] = None


class AiStopRequest(BaseModel):
    task_id: str = Field(..., min_length=4, max_length=128)


class AiRevertRequest(BaseModel):
    project_id: UUID
    change_id: str = Field(..., min_length=4, max_length=128)


class AiApproveRequest(BaseModel):
    project_id: UUID
    proposal_id: str = Field(..., min_length=4, max_length=128)
    decision: Literal["approve", "reject"]


def _raise_http_for_gemini_error(exc: GeminiIntegrationError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


@router.get("/status")
async def get_ai_status(current_user: User = Depends(get_current_user)):
    """Return Gemini integration availability without ever exposing secret keys."""
    return {
        "configured": settings.is_gemini_configured,
        "model": settings.effective_gemini_model,
        "timeout_seconds": settings.GEMINI_TIMEOUT_SECONDS,
        "control_modes": ["autonomous", "interactive"],
        "target_modes": ["cloud", "local"],
    }


@router.get("/context/{project_id}")
async def get_ai_context_endpoint(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, min_role=MemberRole.VIEWER)
    ctx = get_project_ai_context(str(project_id), str(current_user.id))
    return {
        "project_id": ctx.project_id,
        "stage": ctx.stage,
        "tech_stack": ctx.tech_stack,
        "requirements": ctx.requirements,
        "plan_markdown": ctx.plan_markdown,
        "implemented_files": ctx.implemented_files,
        "file_changes": [
            {
                "change_id": c.change_id,
                "path": c.path,
                "action": c.action,
                "diff_preview": c.diff_preview,
                "reverted": c.reverted,
                "timestamp": c.timestamp,
            }
            for c in ctx.file_changes[-30:]
        ],
        "terminal_logs": ctx.terminal_logs[-20:],
        "conversation": ctx.conversation[-30:],
        "pending_proposals": [
            {
                "proposal_id": p.proposal_id,
                "action": p.action,
                "path": p.path,
                "new_path": p.new_path,
                "command": p.command,
                "summary": p.summary,
                "status": p.status,
                "diff_preview": p.diff_preview,
                "content_preview": (p.content or "")[:600] if p.content is not None else None,
            }
            for p in ctx.pending_proposals.values()
        ],
    }


@router.post("/chat")
async def chat_with_ai(
    req: AiChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Read-only Chat Mode for Q&A, code explanations, and snippets."""
    await verify_project_access(req.project_id, current_user, db, min_role=MemberRole.VIEWER)
    try:
        return await run_chat_assistant(
            project_id=req.project_id,
            user=current_user,
            db=db,
            prompt=req.prompt,
            attached_files=req.attached_files,
        )
    except GeminiIntegrationError as exc:
        _raise_http_for_gemini_error(exc)


@router.post("/plan")
async def create_ai_plan(
    req: AiPlanRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(req.project_id, current_user, db, min_role=MemberRole.EDITOR)
    ctx = get_project_ai_context(str(req.project_id), str(current_user.id))
    try:
        result = await generate_architecture_plan(
            project_id=req.project_id,
            user=current_user,
            db=db,
            prompt=req.prompt,
            ctx=ctx,
        )
        return result
    except GeminiIntegrationError as exc:
        _raise_http_for_gemini_error(exc)


async def _run_background_agent(
    task_id: str,
    project_id: UUID,
    user: User,
    prompt: str,
    include_plan: bool,
) -> None:
    rec = get_ai_task(task_id)
    if not rec:
        return
    async with AsyncSessionLocal() as bg_db:
        try:
            await run_development_agent(
                task=rec,
                project_id=project_id,
                user=user,
                db=bg_db,
                prompt=prompt,
                include_plan=include_plan,
            )
        except Exception:
            # Task record already captures status/error and emits WS event
            pass


@router.post("/generate")
async def generate_with_ai(
    req: AiGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(req.project_id, current_user, db, min_role=MemberRole.EDITOR)
    task = create_ai_task(
        project_id=str(req.project_id),
        user_id=str(current_user.id),
        mode="generate",
        control_mode=req.control_mode,
        target_mode=req.target_mode,
    )

    if req.async_run:
        bg_task = asyncio.create_task(
            _run_background_agent(
                task.task_id,
                req.project_id,
                current_user,
                req.prompt,
                req.include_plan,
            )
        )
        _background_tasks[task.task_id] = bg_task
        return {
            "task_id": task.task_id,
            "status": "running",
            "control_mode": req.control_mode,
            "target_mode": req.target_mode,
        }

    try:
        return await run_development_agent(
            task=task,
            project_id=req.project_id,
            user=current_user,
            db=db,
            prompt=req.prompt,
            include_plan=req.include_plan,
            attached_files=req.attached_files,
        )
    except GeminiCancelledError:
        return {"task_id": task.task_id, "status": "cancelled"}
    except GeminiIntegrationError as exc:
        _raise_http_for_gemini_error(exc)


@router.post("/continue")
async def continue_with_ai(
    req: AiContinueRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(req.project_id, current_user, db, min_role=MemberRole.EDITOR)
    task = create_ai_task(
        project_id=str(req.project_id),
        user_id=str(current_user.id),
        mode="continue",
        control_mode=req.control_mode,
        target_mode=req.target_mode,
    )

    if req.async_run:
        bg_task = asyncio.create_task(
            _run_background_agent(
                task.task_id,
                req.project_id,
                current_user,
                req.prompt,
                False,
            )
        )
        _background_tasks[task.task_id] = bg_task
        return {"task_id": task.task_id, "status": "running"}

    try:
        return await run_development_agent(
            task=task,
            project_id=req.project_id,
            user=current_user,
            db=db,
            prompt=req.prompt,
            include_plan=False,
            attached_files=req.attached_files,
        )
    except GeminiCancelledError:
        return {"task_id": task.task_id, "status": "cancelled"}
    except GeminiIntegrationError as exc:
        _raise_http_for_gemini_error(exc)


@router.post("/stop")
async def stop_ai_endpoint(
    req: AiStopRequest,
    current_user: User = Depends(get_current_user),
):
    stopped = stop_ai_task(req.task_id, user_id=str(current_user.id))
    if not stopped:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI task not found")
    return {"task_id": req.task_id, "status": "cancelled"}


@router.post("/pause")
async def pause_ai_endpoint(
    req: AiStopRequest,
    current_user: User = Depends(get_current_user),
):
    paused = pause_ai_task(req.task_id, user_id=str(current_user.id))
    if not paused:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Running AI task not found")
    return {"task_id": req.task_id, "status": "paused"}


@router.post("/resume")
async def resume_ai_endpoint(
    req: AiStopRequest,
    current_user: User = Depends(get_current_user),
):
    resumed = resume_ai_task(req.task_id, user_id=str(current_user.id))
    if not resumed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paused AI task not found")
    return {"task_id": req.task_id, "status": "running"}


@router.post("/revert")
async def revert_ai_change_endpoint(
    req: AiRevertRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(req.project_id, current_user, db, min_role=MemberRole.EDITOR)
    res = await revert_ai_change(
        project_id=req.project_id,
        user=current_user,
        db=db,
        change_id=req.change_id,
    )
    if res.get("status") == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI file change not found")
    return res


@router.post("/approve")
async def approve_ai_proposal(
    req: AiApproveRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(req.project_id, current_user, db, min_role=MemberRole.EDITOR)
    result = await apply_proposal_decision(
        project_id=req.project_id,
        user=current_user,
        db=db,
        proposal_id=req.proposal_id,
        decision=req.decision,
    )
    if result.get("status") == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found")
    return result


@router.get("/tasks/{task_id}")
async def get_ai_task_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
):
    rec = get_ai_task(task_id)
    if not rec or rec.user_id != str(current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI task not found")
    return {
        "task_id": rec.task_id,
        "project_id": rec.project_id,
        "status": rec.status,
        "control_mode": rec.control_mode,
        "target_mode": rec.target_mode,
        "events": rec.events[-80:],
        "result": rec.result,
        "error": rec.error,
    }


@router.get("/usage")
async def get_ai_usage(current_user: User = Depends(get_current_user)):
    stats = get_user_usage(str(current_user.id))
    return {
        "requests": stats.requests_count,
        "prompt_tokens": stats.prompt_tokens,
        "candidates_tokens": stats.candidates_tokens,
        "total_tokens": stats.total_tokens,
        "model": settings.effective_gemini_model,
    }


@ws_router.websocket("/ws/projects/{project_id}/ai")
async def ai_project_websocket(
    websocket: WebSocket,
    project_id: UUID,
    token: str = Query(...),
):
    """Real-time WebSocket stream for AI planning, tool progress, and cancellation."""
    try:
        claims = await verify_supabase_token(token)
    except Exception:
        await websocket.close(code=4001, reason="Invalid authentication token")
        return

    async with AsyncSessionLocal() as db:
        try:
            user = await provision_or_sync_user(claims, db)
            await verify_project_access(project_id, user, db, min_role=MemberRole.EDITOR)
        except Exception:
            await websocket.close(code=4003, reason="Forbidden")
            return

    await websocket.accept()
    active_task_ids: set[str] = set()

    async def _send_ws(event: Dict[str, Any]) -> None:
        try:
            await websocket.send_json(event)
        except Exception:
            pass

    try:
        await websocket.send_json({
            "type": "ai_ready",
            "configured": settings.is_gemini_configured,
            "model": settings.effective_gemini_model,
        })
        while True:
            msg = await websocket.receive_json()
            action = msg.get("type")
            if action == "stop":
                tid = str(msg.get("task_id") or "")
                if tid:
                    stop_ai_task(tid, user_id=str(user.id))
                    await _send_ws({"type": "agent_cancelled", "task_id": tid})
                continue

            if action in ("plan", "generate", "continue"):
                prompt = str(msg.get("prompt") or "").strip()
                if len(prompt) < 1:
                    await _send_ws({"type": "agent_error", "code": "empty_prompt", "message": "Prompt is required."})
                    continue

                control_mode = "interactive" if msg.get("control_mode") == "interactive" else "autonomous"
                target_mode = "local" if msg.get("target_mode") == "local" else "cloud"

                if action == "plan":
                    async def _run_plan() -> None:
                        async with AsyncSessionLocal() as p_db:
                            ctx = get_project_ai_context(str(project_id), str(user.id))
                            try:
                                await generate_architecture_plan(
                                    project_id=project_id,
                                    user=user,
                                    db=p_db,
                                    prompt=prompt,
                                    ctx=ctx,
                                    on_event=_send_ws,
                                )
                            except GeminiIntegrationError as exc:
                                await _send_ws({"type": "agent_error", "code": exc.code, "message": exc.message})

                    asyncio.create_task(_run_plan())
                    continue

                task = create_ai_task(
                    project_id=str(project_id),
                    user_id=str(user.id),
                    mode=action,
                    control_mode=control_mode,
                    target_mode=target_mode,
                )
                active_task_ids.add(task.task_id)

                async def _run_agent_ws(t=task, inc_plan=(action == "generate")) -> None:
                    async with AsyncSessionLocal() as a_db:
                        try:
                            await run_development_agent(
                                task=t,
                                project_id=project_id,
                                user=user,
                                db=a_db,
                                prompt=prompt,
                                include_plan=inc_plan,
                                on_event=_send_ws,
                            )
                        except Exception:
                            pass

                asyncio.create_task(_run_agent_ws())
    except WebSocketDisconnect:
        for tid in active_task_ids:
            stop_ai_task(tid, user_id=str(user.id))
