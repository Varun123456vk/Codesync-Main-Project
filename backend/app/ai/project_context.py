"""
Per-Project, Per-User AI Development Context & Controlled Retrieval.
Strictly isolates memory by (project_id, user_id) so context never leaks across
projects or users.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings


@dataclass
class PendingProposal:
    proposal_id: str
    action: str  # create_file | update_file | delete_file | install_deps
    path: str
    content: Optional[str] = None
    expected_hash: Optional[str] = None
    summary: str = ""
    status: str = "pending"  # pending | approved | rejected


@dataclass
class ProjectAiContext:
    project_id: str
    user_id: str
    stage: str = "idle"
    requirements: str = ""
    plan_markdown: str = ""
    tech_stack: List[str] = field(default_factory=list)
    implemented_files: List[str] = field(default_factory=list)
    pending_tasks: List[str] = field(default_factory=list)
    last_errors: List[str] = field(default_factory=list)
    conversation: List[Dict[str, str]] = field(default_factory=list)
    pending_proposals: Dict[str, PendingProposal] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


_contexts: Dict[Tuple[str, str], ProjectAiContext] = {}


def get_project_ai_context(project_id: str, user_id: str) -> ProjectAiContext:
    key = (str(project_id), str(user_id))
    if key not in _contexts:
        _contexts[key] = ProjectAiContext(project_id=str(project_id), user_id=str(user_id))
    return _contexts[key]


def build_controlled_context_summary(
    ctx: ProjectAiContext,
    files: List[Dict[str, Any]],
    key_contents: Optional[Dict[str, str]] = None,
) -> str:
    """
    Build a bounded context summary under GEMINI_MAX_CONTEXT_CHARS without dumping
    every file in large repositories.
    """
    parts: List[str] = [
        f"Current Stage: {ctx.stage}",
        f"Project Files ({len(files)}):",
        "\n".join(f"- {f['path']} ({f['file_type']})" for f in files[:120]),
    ]
    if ctx.plan_markdown:
        parts.append("Approved Architecture Plan:\n" + ctx.plan_markdown[:6000])
    if ctx.implemented_files:
        parts.append("Recently Implemented Files:\n" + "\n".join(f"- {p}" for p in ctx.implemented_files[-20:]))
    if ctx.last_errors:
        parts.append("Recent Execution Errors:\n" + "\n".join(ctx.last_errors[-5:]))
    if key_contents:
        parts.append("Key Configuration/Entry File Contents:")
        for p, body in key_contents.items():
            parts.append(f"--- {p} ---\n{body[:4000]}")

    combined = "\n\n".join(parts)
    return combined[: settings.GEMINI_MAX_CONTEXT_CHARS]
