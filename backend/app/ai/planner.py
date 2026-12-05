"""
Structured Architecture Planner (Phases 1-2) using Google Gemini.
Produces a clear requirements analysis, tech stack, file structure, and
implementation/verification plan before multi-file generation begins.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.file_operations import ai_list_files, ai_read_file
from app.ai.gemini_client import stream_with_gemini
from app.ai.project_context import ProjectAiContext, build_controlled_context_summary
from app.models.user import User

PLANNER_SYSTEM_INSTRUCTION = """You are CodeSync AI Architect inside a real-time collaborative IDE.
Analyze the user's software development request and produce a concise, actionable architecture plan in Markdown.
Structure your response with these exact sections:
1. ## Requirements Analysis
2. ## Technology Stack & Dependencies
3. ## Planned File Structure
4. ## Implementation Steps
5. ## Verification & Testing Strategy

Respect existing files in the project. Do not invent secrets or API keys. Keep file paths relative to the workspace root."""


async def generate_architecture_plan(
    *,
    project_id: UUID,
    user: User,
    db: AsyncSession,
    prompt: str,
    ctx: ProjectAiContext,
    cancel_event: Optional[asyncio.Event] = None,
    on_event: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
) -> Dict[str, Any]:
    """Generate and stream a structured development plan into `ctx`."""
    ctx.stage = "planning"
    ctx.requirements = prompt
    ctx.updated_at = datetime.now(timezone.utc)

    files = await ai_list_files(project_id, user, db)
    key_contents: Dict[str, str] = {}
    for candidate in ("package.json", "requirements.txt", "README.md", "pyproject.toml"):
        if any(f["path"] == candidate for f in files):
            try:
                data = await ai_read_file(project_id, user, db, candidate)
                if data.get("ok"):
                    key_contents[candidate] = data["content"]
            except Exception:
                pass

    context_summary = build_controlled_context_summary(ctx, files, key_contents)
    full_prompt = (
        f"Workspace Context:\n{context_summary}\n\n"
        f"User Request:\n{prompt.strip()}\n\n"
        "Produce the structured architecture and implementation plan."
    )

    chunks: list[str] = []
    usage: Dict[str, int] = {"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0}

    async for item in stream_with_gemini(
        user_id=str(user.id),
        contents=full_prompt,
        system_instruction=PLANNER_SYSTEM_INSTRUCTION,
        cancel_event=cancel_event,
    ):
        if item["type"] == "delta":
            text = item["text"]
            chunks.append(text)
            if on_event:
                await on_event({"type": "plan_delta", "text": text})
        elif item["type"] == "usage":
            usage = item["usage"]

    plan_markdown = "".join(chunks).strip()
    ctx.plan_markdown = plan_markdown
    ctx.stage = "planned"
    ctx.conversation.append({"role": "user", "content": prompt.strip()})
    ctx.conversation.append({"role": "assistant", "content": plan_markdown})
    ctx.updated_at = datetime.now(timezone.utc)

    if on_event:
        await on_event({"type": "plan_complete", "plan_markdown": plan_markdown, "usage": usage})

    return {
        "stage": ctx.stage,
        "plan_markdown": plan_markdown,
        "usage": usage,
    }
