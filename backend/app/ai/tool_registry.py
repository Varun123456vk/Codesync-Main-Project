"""
Controlled Tool Registry for Gemini Function Calling in CodeSync.

Gemini proposes tool calls; CodeSync's backend validates arguments, enforces
permissions, checks execution mode (Cloud vs Local) and user control mode
(Autonomous vs Interactive), and executes permitted actions safely.
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional
from uuid import UUID

from google.genai import types as genai_types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.file_operations import (
    ai_apply_patch,
    ai_create_directory,
    ai_create_or_update_file,
    ai_delete_file,
    ai_find_references,
    ai_list_files,
    ai_read_file,
    ai_rename_file,
    ai_search_project,
    compute_unified_diff,
)
from app.ai.project_context import (
    AiFileChangeRecord,
    PendingProposal,
    ProjectAiContext,
    analyze_project_architecture,
    is_excluded_ai_path,
)
from app.execution.project_builder import execute_project_program, inspect_project_build
from app.execution.workspace_runner import workspace_terminal_manager
from app.models.file import ProjectFile
from app.models.user import MemberRole, User
from app.api.deps import verify_project_access


def get_gemini_tool_declarations() -> List[genai_types.Tool]:
    """Return official `google.genai.types.Tool` declarations for CodeSync workspace operations."""
    decls = [
        genai_types.FunctionDeclaration(
            name="list_project_files",
            description="List all files and folders in the current CodeSync project.",
            parameters=genai_types.Schema(type=genai_types.Type.OBJECT, properties={}),
        ),
        genai_types.FunctionDeclaration(
            name="get_project_structure",
            description="Inspect project config files (package.json, requirements.txt, etc.) and entry points.",
            parameters=genai_types.Schema(type=genai_types.Type.OBJECT, properties={}),
        ),
        genai_types.FunctionDeclaration(
            name="read_file",
            description="Read the current text content and hash of a project file.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"path": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["path"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="create_file",
            description="Create a new source or config file in the project (synced to Yjs).",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={
                    "path": genai_types.Schema(type=genai_types.Type.STRING),
                    "content": genai_types.Schema(type=genai_types.Type.STRING),
                    "summary": genai_types.Schema(type=genai_types.Type.STRING),
                },
                required=["path", "content"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="update_file",
            description="Update an existing project file safely with conflict detection.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={
                    "path": genai_types.Schema(type=genai_types.Type.STRING),
                    "content": genai_types.Schema(type=genai_types.Type.STRING),
                    "expected_hash": genai_types.Schema(type=genai_types.Type.STRING),
                    "summary": genai_types.Schema(type=genai_types.Type.STRING),
                },
                required=["path", "content"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="create_directory",
            description="Create a directory in the project explorer.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"path": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["path"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="delete_file",
            description="Request deletion of a project file (always requires user approval).",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"path": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["path"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="search_project",
            description="Search across project text files for a symbol or substring.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"query": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["query"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="run_tests",
            description="Execute a project entry point or test script in the isolated Cloud sandbox and return stdout/stderr/exit_code.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"entry_file": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["entry_file"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="apply_patch",
            description="Apply a targeted search-and-replace patch to an existing project file.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={
                    "path": genai_types.Schema(type=genai_types.Type.STRING),
                    "search_block": genai_types.Schema(type=genai_types.Type.STRING),
                    "replace_block": genai_types.Schema(type=genai_types.Type.STRING),
                    "expected_hash": genai_types.Schema(type=genai_types.Type.STRING),
                    "summary": genai_types.Schema(type=genai_types.Type.STRING),
                },
                required=["path", "search_block", "replace_block"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="rename_file",
            description="Rename or move an existing project file safely.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={
                    "old_path": genai_types.Schema(type=genai_types.Type.STRING),
                    "new_path": genai_types.Schema(type=genai_types.Type.STRING),
                },
                required=["old_path", "new_path"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="find_references",
            description="Find exact symbol references across project files.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"symbol": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["symbol"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="run_command",
            description="Execute a command inside the isolated CodeSync workspace sandbox (dependency installs require user approval).",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"command": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["command"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="preview_application",
            description="Open an HTML entry file in CodeSync's sandboxed Web Preview.",
            parameters=genai_types.Schema(
                type=genai_types.Type.OBJECT,
                properties={"html_file": genai_types.Schema(type=genai_types.Type.STRING)},
                required=["html_file"],
            ),
        ),
    ]
    return [genai_types.Tool(function_declarations=decls)]


def _is_sensitive_config_path(path: str) -> bool:
    low = (path or "").lower()
    return any(
        tok in low
        for tok in (
            "auth",
            "security",
            "rls",
            "supabase",
            "migration",
            "alembic",
            "config.py",
        )
    )


def _command_requires_approval(command: str) -> bool:
    low = (command or "").strip().lower()
    if any(
        tok in low
        for tok in (
            "pip install",
            "npm install",
            "npm i ",
            "npm uninstall",
            "pip uninstall",
            "rm ",
            "del ",
        )
    ):
        return True
    return False


def _record_file_change(ctx: ProjectAiContext, res: Dict[str, Any]) -> None:
    action = res.get("action")
    path = res.get("path")
    if action in ("created", "updated", "renamed") and path:
        ctx.file_changes.append(
            AiFileChangeRecord(
                change_id=str(uuid.uuid4()),
                path=path,
                action=action,
                previous_content=res.get("previous_content"),
                previous_path=res.get("old_path"),
                diff_preview=res.get("diff_preview") or "",
            )
        )
        if path not in ctx.implemented_files:
            ctx.implemented_files.append(path)


async def execute_ai_tool(
    *,
    tool_name: str,
    args: Dict[str, Any],
    project_id: UUID,
    user: User,
    db: AsyncSession,
    ctx: ProjectAiContext,
    control_mode: str = "autonomous",  # autonomous | interactive
) -> Dict[str, Any]:
    """Validate and execute a single Gemini tool call against the authorized project."""
    if tool_name == "list_project_files":
        files = await ai_list_files(project_id, user, db)
        return {"ok": True, "files": files}

    if tool_name == "get_project_structure":
        await verify_project_access(project_id, user, db, MemberRole.VIEWER)
        f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        all_rows = [f for f in f_res.scalars().all() if not is_excluded_ai_path(f.path)]
        text_files = [(f.path, f.content or "") for f in all_rows if (f.file_type or "text") == "text"]
        file_dicts = [{"path": f.path, "file_type": f.file_type or "text"} for f in all_rows]
        contents_map = {p: c for p, c in text_files[:30]}
        return {
            "ok": True,
            "structure": inspect_project_build(text_files),
            "architecture": analyze_project_architecture(file_dicts, contents_map),
        }

    if tool_name == "read_file":
        return await ai_read_file(project_id, user, db, str(args.get("path") or ""))

    if tool_name == "search_project":
        matches = await ai_search_project(project_id, user, db, str(args.get("query") or ""))
        return {"ok": True, "matches": matches}

    if tool_name == "find_references":
        refs = await ai_find_references(project_id, user, db, str(args.get("symbol") or ""))
        return {"ok": True, "references": refs}

    if tool_name == "create_directory":
        return await ai_create_directory(project_id, user, db, str(args.get("path") or ""))

    if tool_name == "rename_file":
        old_path = str(args.get("old_path") or "")
        new_path = str(args.get("new_path") or "")
        if control_mode == "interactive":
            pid = str(uuid.uuid4())
            ctx.pending_proposals[pid] = PendingProposal(
                proposal_id=pid,
                action="rename_file",
                path=old_path,
                new_path=new_path,
                summary=f"Rename {old_path} -> {new_path}",
            )
            return {"ok": True, "status": "awaiting_approval", "proposal_id": pid, "action": "rename_file", "path": old_path, "new_path": new_path}
        res = await ai_rename_file(project_id, user, db, old_path=old_path, new_path=new_path)
        _record_file_change(ctx, res)
        return res

    if tool_name == "apply_patch":
        path = str(args.get("path") or "")
        search_block = str(args.get("search_block") or "")
        replace_block = str(args.get("replace_block") or "")
        expected_hash = args.get("expected_hash")
        summary = str(args.get("summary") or f"Gemini patched {path}")
        if control_mode == "interactive" or _is_sensitive_config_path(path):
            current = await ai_read_file(project_id, user, db, path)
            cur_text = current.get("content", "") if current.get("ok") else ""
            if search_block not in cur_text:
                return {"ok": False, "error": f"Target search block not found in '{path}'."}
            new_text = cur_text.replace(search_block, replace_block, 1)
            pid = str(uuid.uuid4())
            ctx.pending_proposals[pid] = PendingProposal(
                proposal_id=pid,
                action="update_file",
                path=path,
                content=new_text,
                expected_hash=expected_hash or current.get("content_hash"),
                summary=summary,
                diff_preview=compute_unified_diff(cur_text, new_text, path),
            )
            return {"ok": True, "status": "awaiting_approval", "proposal_id": pid, "action": "update_file", "path": path, "diff_preview": ctx.pending_proposals[pid].diff_preview}
        res = await ai_apply_patch(
            project_id,
            user,
            db,
            path=path,
            search_block=search_block,
            replace_block=replace_block,
            expected_hash=expected_hash,
            summary=summary,
        )
        _record_file_change(ctx, res)
        return res

    if tool_name in ("create_file", "update_file"):
        path = str(args.get("path") or "")
        content = str(args.get("content") or "")
        expected_hash = args.get("expected_hash")
        summary = str(args.get("summary") or f"Gemini {tool_name} {path}")
        if control_mode == "interactive" or _is_sensitive_config_path(path):
            current = await ai_read_file(project_id, user, db, path)
            cur_text = current.get("content", "") if current.get("ok") else ""
            diff_preview = compute_unified_diff(cur_text, content, path)
            pid = str(uuid.uuid4())
            ctx.pending_proposals[pid] = PendingProposal(
                proposal_id=pid,
                action=tool_name,
                path=path,
                content=content,
                expected_hash=expected_hash,
                summary=summary,
                diff_preview=diff_preview,
            )
            return {
                "ok": True,
                "status": "awaiting_approval",
                "proposal_id": pid,
                "action": tool_name,
                "path": path,
                "diff_preview": diff_preview,
            }
        res = await ai_create_or_update_file(
            project_id,
            user,
            db,
            path=path,
            content=content,
            expected_hash=expected_hash,
            summary=summary,
        )
        _record_file_change(ctx, res)
        return res

    if tool_name == "delete_file":
        # Destructive operation: always require user approval
        path = str(args.get("path") or "")
        pid = str(uuid.uuid4())
        ctx.pending_proposals[pid] = PendingProposal(
            proposal_id=pid,
            action="delete_file",
            path=path,
            summary=f"Delete {path}",
        )
        return {
            "ok": True,
            "status": "awaiting_approval",
            "proposal_id": pid,
            "action": "delete_file",
            "path": path,
            "message": f"Deletion of '{path}' requires explicit user approval.",
        }

    if tool_name == "run_tests":
        entry_file = str(args.get("entry_file") or "")
        f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        text_files = [(f.path, f.content or "") for f in f_res.scalars().all() if (f.file_type or "text") == "text"]
        exec_res = await execute_project_program(
            project_id=str(project_id),
            user_id=str(user.id),
            files=text_files,
            binary_files=[],
            entry_file=entry_file,
            timeout_seconds=15,
        )
        if exec_res.exit_code != 0 and exec_res.stderr:
            ctx.last_errors.append(f"[{entry_file}] {exec_res.stderr[:500]}")
        return {
            "ok": exec_res.exit_code == 0,
            "status": exec_res.status,
            "exit_code": exec_res.exit_code,
            "stdout": exec_res.stdout[:4000],
            "stderr": exec_res.stderr[:4000],
            "duration_ms": exec_res.duration_ms,
        }

    if tool_name == "run_command":
        await verify_project_access(project_id, user, db, MemberRole.EDITOR)
        command = str(args.get("command") or "").strip()
        if not command:
            return {"ok": False, "error": "Command cannot be empty."}
        low_cmd = command.lower()
        if low_cmd.startswith(("git ", "gh ")) or low_cmd in ("git", "gh"):
            return {
                "ok": False,
                "error": "Git/GitHub operations are not permitted via AI tools. Only the Project Owner may manage Git in the Source Control panel.",
            }
        if _command_requires_approval(command):
            pid = str(uuid.uuid4())
            ctx.pending_proposals[pid] = PendingProposal(
                proposal_id=pid,
                action="run_command",
                path=command,
                command=command,
                summary=f"Execute command: {command}",
            )
            return {
                "ok": True,
                "status": "awaiting_approval",
                "proposal_id": pid,
                "action": "run_command",
                "path": command,
                "message": f"Command '{command}' requires explicit user approval.",
            }
        f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        files = f_res.scalars().all()
        sess_key = f"ai:{project_id}:{user.id}"
        sess = workspace_terminal_manager.get_or_create_session(
            session_id=sess_key,
            project_id=str(project_id),
            user_id=str(user.id),
            files=files,
        )
        cmd_res = await workspace_terminal_manager.execute_command(sess=sess, command=command, timeout_seconds=30)
        log_entry = {
            "command": command,
            "exit_code": cmd_res["exit_code"],
            "stdout": cmd_res["stdout"][:4000],
            "stderr": cmd_res["stderr"][:4000],
            "duration_ms": cmd_res["duration_ms"],
        }
        ctx.terminal_logs.append(log_entry)
        if cmd_res["exit_code"] != 0 and cmd_res["stderr"]:
            ctx.last_errors.append(f"[{command}] {cmd_res['stderr'][:500]}")
        return {"ok": cmd_res["exit_code"] == 0, **log_entry}

    if tool_name == "preview_application":
        html_file = str(args.get("html_file") or "index.html")
        return {"ok": True, "action": "preview_application", "html_file": html_file}

    return {"ok": False, "error": f"Unknown tool '{tool_name}'."}
