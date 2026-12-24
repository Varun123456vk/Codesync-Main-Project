"""
Autonomous & Interactive AI Development Agent Loop powered by Google Gemini.

Coordinates:
- Multi-turn Gemini function calling
- Controlled workspace file mutations synced through PostgreSQL + Yjs CRDT
- Cloud / Local project execution & automatic error-fix iterations
- Progressive real-time WebSocket event streaming & cancellation (`stop_ai_task`)
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional
from uuid import UUID

from google.genai import types as genai_types
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.file_operations import (
    ai_create_or_update_file,
    ai_delete_file,
    ai_list_files,
    ai_read_file,
    ai_rename_file,
    ai_revert_file_change,
)
from app.ai.gemini_client import (
    GeminiCancelledError,
    GeminiIntegrationError,
    generate_with_gemini,
)
from app.ai.planner import generate_architecture_plan
from app.ai.project_context import (
    AiFileChangeRecord,
    PendingProposal,
    ProjectAiContext,
    build_controlled_context_summary,
    get_project_ai_context,
    select_relevant_files,
)
from app.ai.tool_registry import _record_file_change, execute_ai_tool, get_gemini_tool_declarations
from app.execution.workspace_runner import workspace_terminal_manager
from app.models.file import ProjectFile
from app.models.user import User
from app.services.collab_manager import collab_manager
from sqlalchemy import select

AGENT_SYSTEM_INSTRUCTION = """You are CodeSync AI Software Engineer working inside a real-time collaborative IDE.
Your job is to build, update, verify, and fix full applications cleanly and accurately using the provided tools.

Rules:
1. Inspect existing project files with `list_project_files`, `get_project_structure`, or `read_file` before overwriting existing code.
2. When modifying an existing file, pass `expected_hash` from `read_file` if you want to guard against concurrent collaborator edits.
3. Write clean, production-ready code with complete imports and configuration files (`package.json`, `requirements.txt`, etc. when needed).
4. After generating or updating runnable code, call `run_tests` (respecting the configured target_mode) to verify execution. If `run_tests` fails, inspect the error output, fix the code, and re-run `run_tests`.
5. Never invent secrets, API keys, or credentials. Use environment variable placeholders in `.env.example` if needed.
6. In `interactive` mode, file mutations may return `status: "pending_approval"`. Summarize proposed changes clearly and stop so the user can approve them.
7. When finished, provide a concise summary of what was created/updated, verification results, and any next steps."""


@dataclass
class AiTaskRecord:
    task_id: str
    project_id: str
    user_id: str
    mode: str
    control_mode: str
    target_mode: str
    status: str = "queued"  # queued | running | paused | awaiting_approval | completed | failed | cancelled
    events: List[Dict[str, Any]] = field(default_factory=list)
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    pause_event: asyncio.Event = field(default_factory=asyncio.Event)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        self.pause_event.set()


_tasks: Dict[str, AiTaskRecord] = {}


def create_ai_task(
    *,
    project_id: str,
    user_id: str,
    mode: str = "generate",
    control_mode: str = "autonomous",
    target_mode: str = "cloud",
) -> AiTaskRecord:
    task_id = uuid.uuid4().hex
    rec = AiTaskRecord(
        task_id=task_id,
        project_id=str(project_id),
        user_id=str(user_id),
        mode=mode,
        control_mode=control_mode,
        target_mode=target_mode,
    )
    _tasks[task_id] = rec
    return rec


def get_ai_task(task_id: str) -> Optional[AiTaskRecord]:
    return _tasks.get(task_id)


def stop_ai_task(task_id: str, user_id: Optional[str] = None) -> bool:
    rec = _tasks.get(task_id)
    if not rec:
        return False
    if user_id and rec.user_id != str(user_id):
        return False
    rec.cancel_event.set()
    rec.pause_event.set()
    if rec.status in ("queued", "running", "paused"):
        rec.status = "cancelled"
        rec.updated_at = datetime.now(timezone.utc)
    return True


def pause_ai_task(task_id: str, user_id: Optional[str] = None) -> bool:
    rec = _tasks.get(task_id)
    if not rec or (user_id and rec.user_id != str(user_id)):
        return False
    if rec.status == "running":
        rec.pause_event.clear()
        rec.status = "paused"
        rec.updated_at = datetime.now(timezone.utc)
        return True
    return False


def resume_ai_task(task_id: str, user_id: Optional[str] = None) -> bool:
    rec = _tasks.get(task_id)
    if not rec or (user_id and rec.user_id != str(user_id)):
        return False
    if rec.status == "paused":
        rec.status = "running"
        rec.pause_event.set()
        rec.updated_at = datetime.now(timezone.utc)
        return True
    return False


async def _emit_event(
    task: AiTaskRecord,
    event: Dict[str, Any],
    on_event: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
) -> None:
    enriched = {
        "task_id": task.task_id,
        "project_id": task.project_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **event,
    }
    task.events.append(enriched)
    task.updated_at = datetime.now(timezone.utc)
    await collab_manager.broadcast_project_event(
        task.project_id,
        {"type": "ai_event", "event": enriched},
    )
    if on_event:
        await on_event(enriched)


def _extract_function_calls(resp: Any) -> List[Any]:
    calls = getattr(resp, "function_calls", None)
    if calls:
        return list(calls)
    extracted: List[Any] = []
    for cand in getattr(resp, "candidates", None) or []:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                extracted.append(fc)
    return extracted


def _extract_text(resp: Any) -> str:
    txt = getattr(resp, "text", None)
    if txt:
        return str(txt)
    parts: List[str] = []
    for cand in getattr(resp, "candidates", None) or []:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            t = getattr(part, "text", None)
            if t:
                parts.append(str(t))
    return "\n".join(parts).strip()


def _serialize_proposals(ctx: ProjectAiContext) -> List[Dict[str, Any]]:
    return [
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
    ]


async def run_chat_assistant(
    *,
    project_id: UUID,
    user: User,
    db: AsyncSession,
    prompt: str,
    attached_files: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Read-only Chat Mode: answers questions and provides guidance without mutating files."""
    ctx = get_project_ai_context(str(project_id), str(user.id))
    files = await ai_list_files(project_id, user, db)
    relevant_paths = select_relevant_files(prompt, files, attached_paths=attached_files, max_files=8)
    key_contents: Dict[str, str] = {}
    for p in relevant_paths:
        try:
            data = await ai_read_file(project_id, user, db, p)
            if data.get("ok"):
                key_contents[p] = data["content"]
        except Exception:
            pass

    context_summary = build_controlled_context_summary(ctx, files, key_contents)
    history_text = "\n".join(
        f"{m['role'].upper()}: {m['content'][:1200]}" for m in ctx.conversation[-6:]
    )
    full_prompt = (
        f"Project Context:\n{context_summary}\n\n"
        + (f"Recent Conversation:\n{history_text}\n\n" if history_text else "")
        + f"User Question:\n{prompt.strip()}"
    )
    resp, usage = await generate_with_gemini(
        user_id=str(user.id),
        contents=full_prompt,
        system_instruction=(
            "You are CodeSync AI Assistant in read-only Chat Mode. "
            "Answer programming questions, explain code/errors, and provide snippets clearly. "
            "Do NOT claim to have modified files or executed commands."
        ),
    )
    answer = _extract_text(resp) or "I could not generate a response."
    ctx.conversation.append({"role": "user", "content": prompt.strip()})
    ctx.conversation.append({"role": "assistant", "content": answer})
    ctx.updated_at = datetime.now(timezone.utc)
    return {"mode": "chat", "answer": answer, "usage": usage, "referenced_files": relevant_paths}


async def run_development_agent(
    *,
    task: AiTaskRecord,
    project_id: UUID,
    user: User,
    db: AsyncSession,
    prompt: str,
    include_plan: bool = True,
    attached_files: Optional[List[str]] = None,
    max_turns: int = 12,
    on_event: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
) -> Dict[str, Any]:
    """
    Execute the multi-step Gemini development agent loop for a project.
    """
    ctx = get_project_ai_context(str(project_id), str(user.id))
    task.status = "running"
    task.updated_at = datetime.now(timezone.utc)
    await _emit_event(
        task,
        {
            "type": "agent_started",
            "control_mode": task.control_mode,
            "target_mode": task.target_mode,
        },
        on_event,
    )

    total_usage = {"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0}
    changed_files: List[str] = []
    tool_history: List[Dict[str, Any]] = []

    try:
        # Optional Phase 1-2 Planning step
        if include_plan and not ctx.plan_markdown:
            plan_res = await generate_architecture_plan(
                project_id=project_id,
                user=user,
                db=db,
                prompt=prompt,
                ctx=ctx,
                cancel_event=task.cancel_event,
                on_event=lambda ev: _emit_event(task, ev, on_event),
            )
            for k in total_usage:
                total_usage[k] += int(plan_res.get("usage", {}).get(k, 0))

        ctx.stage = "implementing"
        files = await ai_list_files(project_id, user, db)
        relevant_paths = select_relevant_files(prompt, files, attached_paths=attached_files, max_files=8)
        key_contents: Dict[str, str] = {}
        for candidate in relevant_paths:
            try:
                data = await ai_read_file(project_id, user, db, candidate)
                if data.get("ok"):
                    key_contents[candidate] = data["content"]
            except Exception:
                pass

        context_summary = build_controlled_context_summary(ctx, files, key_contents)
        initial_message = (
            f"Project Context:\n{context_summary}\n\n"
            f"Control Mode: {task.control_mode}\n"
            f"Execution Target Mode: {task.target_mode}\n\n"
            f"User Request:\n{prompt.strip()}\n\n"
            "Proceed to inspect, create/update files, and verify the application."
        )

        contents: List[Any] = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text=initial_message)],
            )
        ]
        tools = get_gemini_tool_declarations()
        final_summary = ""

        for turn in range(max_turns):
            if task.cancel_event.is_set():
                raise GeminiCancelledError()
            if not task.pause_event.is_set():
                await _emit_event(task, {"type": "agent_paused"}, on_event)
                await task.pause_event.wait()
                if task.cancel_event.is_set():
                    raise GeminiCancelledError()
                await _emit_event(task, {"type": "agent_resumed"}, on_event)

            await _emit_event(task, {"type": "agent_turn", "turn": turn + 1}, on_event)

            resp, usage = await generate_with_gemini(
                user_id=str(user.id),
                contents=contents,
                system_instruction=AGENT_SYSTEM_INSTRUCTION,
                tools=tools,
                cancel_event=task.cancel_event,
            )
            for k in total_usage:
                total_usage[k] += int(usage.get(k, 0))

            # Preserve model turn in conversation contents
            candidates = getattr(resp, "candidates", None) or []
            if candidates and getattr(candidates[0], "content", None) is not None:
                contents.append(candidates[0].content)

            fn_calls = _extract_function_calls(resp)
            if not fn_calls:
                final_summary = _extract_text(resp)
                break

            fn_response_parts: List[genai_types.Part] = []
            for fc in fn_calls:
                if task.cancel_event.is_set():
                    raise GeminiCancelledError()
                tool_name = getattr(fc, "name", "")
                raw_args = getattr(fc, "args", None) or {}
                args = dict(raw_args) if isinstance(raw_args, dict) else {}

                if tool_name == "run_tests" and "target_mode" not in args:
                    args["target_mode"] = task.target_mode

                await _emit_event(
                    task,
                    {"type": "tool_call", "tool": tool_name, "args": {k: (v if k != "content" else f"<{len(str(v))} chars>") for k, v in args.items()}},
                    on_event,
                )

                result = await execute_ai_tool(
                    tool_name=tool_name,
                    args=args,
                    project_id=project_id,
                    user=user,
                    db=db,
                    ctx=ctx,
                    control_mode=task.control_mode,
                )
                tool_history.append({"tool": tool_name, "result": result})

                await _emit_event(
                    task,
                    {"type": "tool_result", "tool": tool_name, "result": result},
                    on_event,
                )
                if tool_name in ("run_command", "run_tests"):
                    await _emit_event(
                        task,
                        {
                            "type": "terminal_output",
                            "command": args.get("command") or args.get("entry_file") or tool_name,
                            "exit_code": result.get("exit_code"),
                            "stdout": result.get("stdout", ""),
                            "stderr": result.get("stderr", ""),
                        },
                        on_event,
                    )

                file_action = result.get("action") or result.get("status")
                if file_action in ("created", "updated", "renamed") and result.get("path"):
                    if result["path"] not in changed_files:
                        changed_files.append(result["path"])
                    await _emit_event(
                        task,
                        {"type": "file_changed", "path": result["path"], "action": file_action, "diff_preview": result.get("diff_preview", "")},
                        on_event,
                    )
                elif result.get("status") in ("pending_approval", "awaiting_approval"):
                    await _emit_event(
                        task,
                        {"type": "proposal_created", "proposal": result},
                        on_event,
                    )

                fn_response_parts.append(
                    genai_types.Part.from_function_response(
                        name=tool_name,
                        response=result,
                    )
                )

            contents.append(genai_types.Content(role="user", parts=fn_response_parts))

            # If interactive mode generated pending proposals and no auto-tests ran, pause cleanly
            pending_count = sum(1 for p in ctx.pending_proposals.values() if p.status == "pending")
            if task.control_mode == "interactive" and pending_count > 0:
                task.status = "awaiting_approval"
                ctx.stage = "awaiting_approval"
                break

        if not final_summary and task.status != "awaiting_approval":
            final_summary = "AI development steps completed."

        if task.status != "awaiting_approval":
            task.status = "completed"
            ctx.stage = "completed"

        ctx.conversation.append({"role": "user", "content": prompt.strip()})
        if final_summary:
            ctx.conversation.append({"role": "assistant", "content": final_summary})
        ctx.updated_at = datetime.now(timezone.utc)

        payload = {
            "task_id": task.task_id,
            "status": task.status,
            "stage": ctx.stage,
            "summary": final_summary,
            "plan_markdown": ctx.plan_markdown,
            "changed_files": changed_files,
            "implemented_files": list(ctx.implemented_files),
            "pending_proposals": _serialize_proposals(ctx),
            "tool_history": tool_history,
            "usage": total_usage,
        }
        task.result = payload
        await _emit_event(task, {"type": "agent_complete", **payload}, on_event)
        return payload

    except GeminiCancelledError as exc:
        task.status = "cancelled"
        task.error = exc.message
        ctx.stage = "cancelled"
        await _emit_event(task, {"type": "agent_cancelled", "message": exc.message}, on_event)
        raise
    except GeminiIntegrationError as exc:
        task.status = "failed"
        task.error = exc.message
        ctx.stage = "failed"
        await _emit_event(
            task,
            {"type": "agent_error", "code": exc.code, "message": exc.message},
            on_event,
        )
        raise
    except Exception as exc:
        task.status = "failed"
        task.error = str(exc)
        ctx.stage = "failed"
        await _emit_event(
            task,
            {"type": "agent_error", "code": "agent_execution_error", "message": str(exc)},
            on_event,
        )
        raise


async def apply_proposal_decision(
    *,
    project_id: UUID,
    user: User,
    db: AsyncSession,
    proposal_id: str,
    decision: str,  # approve | reject
) -> Dict[str, Any]:
    """Approve or reject a pending Interactive/destructive AI proposal."""
    ctx = get_project_ai_context(str(project_id), str(user.id))
    proposal: Optional[PendingProposal] = ctx.pending_proposals.get(proposal_id)
    if not proposal:
        return {"status": "not_found", "proposal_id": proposal_id}
    if proposal.status != "pending":
        return {"status": proposal.status, "proposal_id": proposal_id, "path": proposal.path}

    if decision == "reject":
        proposal.status = "rejected"
        await collab_manager.broadcast_project_event(
            str(project_id),
            {
                "type": "ai_event",
                "event": {"type": "proposal_resolved", "proposal_id": proposal_id, "status": "rejected", "path": proposal.path},
            },
        )
        return {"status": "rejected", "proposal_id": proposal_id, "path": proposal.path}

    if decision != "approve":
        return {"status": "invalid_decision", "proposal_id": proposal_id}

    if proposal.action in ("create_file", "update_file"):
        res = await ai_create_or_update_file(
            project_id,
            user,
            db,
            path=proposal.path,
            content=proposal.content or "",
            expected_hash=proposal.expected_hash,
            summary=proposal.summary or "Approved AI change",
        )
        if res.get("action") in ("created", "updated") or res.get("status") in ("created", "updated"):
            proposal.status = "approved"
            _record_file_change(ctx, res)
            await collab_manager.broadcast_project_event(
                str(project_id),
                {
                    "type": "ai_event",
                    "event": {"type": "proposal_resolved", "proposal_id": proposal_id, "status": "approved", "path": proposal.path},
                },
            )
        return {"proposal_id": proposal_id, **res}

    if proposal.action == "rename_file" and proposal.new_path:
        res = await ai_rename_file(project_id, user, db, old_path=proposal.path, new_path=proposal.new_path)
        if res.get("ok"):
            proposal.status = "approved"
            _record_file_change(ctx, res)
        return {"proposal_id": proposal_id, **res}

    if proposal.action == "run_command" and proposal.command:
        f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        files = f_res.scalars().all()
        sess = workspace_terminal_manager.get_or_create_session(
            session_id=f"ai:{project_id}:{user.id}",
            project_id=str(project_id),
            user_id=str(user.id),
            files=files,
        )
        cmd_res = await workspace_terminal_manager.execute_command(sess=sess, command=proposal.command, timeout_seconds=45)
        proposal.status = "approved"
        log_entry = {
            "command": proposal.command,
            "exit_code": cmd_res["exit_code"],
            "stdout": cmd_res["stdout"][:4000],
            "stderr": cmd_res["stderr"][:4000],
            "duration_ms": cmd_res["duration_ms"],
        }
        ctx.terminal_logs.append(log_entry)
        return {"proposal_id": proposal_id, "ok": cmd_res["exit_code"] == 0, "status": "approved", **log_entry}

    if proposal.action == "delete_file":
        res = await ai_delete_file(project_id, user, db, path=proposal.path)
        proposal.status = "approved"
        await collab_manager.broadcast_project_event(
            str(project_id),
            {
                "type": "ai_event",
                "event": {"type": "proposal_resolved", "proposal_id": proposal_id, "status": "approved", "path": proposal.path},
            },
        )
        return {"proposal_id": proposal_id, **res}

    return {"status": "unsupported_action", "proposal_id": proposal_id, "action": proposal.action}


async def revert_ai_change(
    *,
    project_id: UUID,
    user: User,
    db: AsyncSession,
    change_id: str,
) -> Dict[str, Any]:
    ctx = get_project_ai_context(str(project_id), str(user.id))
    record: Optional[AiFileChangeRecord] = next(
        (c for c in ctx.file_changes if c.change_id == change_id),
        None,
    )
    if not record:
        return {"ok": False, "status": "not_found", "change_id": change_id}
    return await ai_revert_file_change(project_id, user, db, record)
