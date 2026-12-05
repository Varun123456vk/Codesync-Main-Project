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
    ai_create_directory,
    ai_create_or_update_file,
    ai_delete_file,
    ai_list_files,
    ai_read_file,
    ai_search_project,
)
from app.ai.project_context import PendingProposal, ProjectAiContext
from app.execution.project_builder import execute_project_program, inspect_project_build
from app.models.file import ProjectFile
from app.models.user import User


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
        f_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
        text_files = [(f.path, f.content or "") for f in f_res.scalars().all() if (f.file_type or "text") == "text"]
        return {"ok": True, "structure": inspect_project_build(text_files)}

    if tool_name == "read_file":
        return await ai_read_file(project_id, user, db, str(args.get("path") or ""))

    if tool_name == "search_project":
        matches = await ai_search_project(project_id, user, db, str(args.get("query") or ""))
        return {"ok": True, "matches": matches}

    if tool_name == "create_directory":
        return await ai_create_directory(project_id, user, db, str(args.get("path") or ""))

    if tool_name in ("create_file", "update_file"):
        path = str(args.get("path") or "")
        content = str(args.get("content") or "")
        expected_hash = args.get("expected_hash")
        summary = str(args.get("summary") or f"Gemini {tool_name} {path}")
        if control_mode == "interactive":
            pid = str(uuid.uuid4())
            ctx.pending_proposals[pid] = PendingProposal(
                proposal_id=pid,
                action=tool_name,
                path=path,
                content=content,
                expected_hash=expected_hash,
                summary=summary,
            )
            return {
                "ok": True,
                "status": "awaiting_approval",
                "proposal_id": pid,
                "action": tool_name,
                "path": path,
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
        if res.get("ok") and path not in ctx.implemented_files:
            ctx.implemented_files.append(path)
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

    if tool_name == "preview_application":
        html_file = str(args.get("html_file") or "index.html")
        return {"ok": True, "action": "preview_application", "html_file": html_file}

    return {"ok": False, "error": f"Unknown tool '{tool_name}'."}
