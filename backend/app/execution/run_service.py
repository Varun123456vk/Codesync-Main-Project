"""
Run Service: orchestrates project authorization, file snapshot retrieval,
PostgreSQL run metadata persistence, and sandbox container lifecycle.
"""
from datetime import datetime, timezone
from typing import List
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_project_access
from app.execution.config import execution_config
from app.execution.container_runner import container_runner
from app.execution.run_models import ProjectRun, RunResponse, RunStartRequest, RunStatus
from app.execution.sandbox_manager import normalize_language, validate_project_bundle
from app.models.file import ProjectFile
from app.models.user import MemberRole, User


def serialize_run(run: ProjectRun) -> RunResponse:
    return RunResponse(
        run_id=run.id,
        project_id=run.project_id,
        started_by=run.started_by,
        language=run.language,
        entry_file=run.entry_file,
        status=RunStatus(run.status),
        exit_code=run.exit_code,
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
        duration_ms=run.duration_ms,
    )


async def start_project_run(
    project_id: UUID,
    req: RunStartRequest,
    current_user: User,
    db: AsyncSession,
) -> RunResponse:
    """Verify project access, validate source bundle, create DB record, and start Docker run."""
    await verify_project_access(project_id, current_user, db, MemberRole.EDITOR)

    lang = normalize_language(req.language, req.entry_file)
    timeout = min(
        max(req.timeout_seconds or execution_config.default_timeout_seconds, execution_config.min_timeout_seconds),
        execution_config.max_timeout_seconds,
    )

    files_res = await db.execute(select(ProjectFile).where(ProjectFile.project_id == project_id))
    files = files_res.scalars().all()
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project contains no files to execute.",
        )

    text_files = [(f.path, f.content) for f in files if (getattr(f, "file_type", "text") or "text") == "text"]
    clean_entry, safe_files = validate_project_bundle(
        text_files,
        req.entry_file,
    )

    run = ProjectRun(
        project_id=project_id,
        started_by=current_user.id,
        language=lang,
        entry_file=clean_entry,
        status=RunStatus.QUEUED.value,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    await container_runner.launch_run(
        run_id=run.id,
        project_id=project_id,
        safe_files=safe_files,
        entry_file=clean_entry,
        timeout_seconds=timeout,
    )
    return serialize_run(run)


async def get_run_status(
    run_id: UUID,
    current_user: User,
    db: AsyncSession,
) -> RunResponse:
    res = await db.execute(select(ProjectRun).where(ProjectRun.id == run_id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    await verify_project_access(run.project_id, current_user, db, MemberRole.VIEWER)
    return serialize_run(run)


async def stop_project_run(
    run_id: UUID,
    current_user: User,
    db: AsyncSession,
) -> RunResponse:
    res = await db.execute(select(ProjectRun).where(ProjectRun.id == run_id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    await verify_project_access(run.project_id, current_user, db, MemberRole.EDITOR)

    await container_runner.stop_run(run.id)
    if run.status in (RunStatus.QUEUED.value, RunStatus.PREPARING.value, RunStatus.RUNNING.value):
        run.status = RunStatus.STOPPED.value
        run.completed_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(run)
    return serialize_run(run)


async def list_project_runs(
    project_id: UUID,
    current_user: User,
    db: AsyncSession,
    limit: int = 20,
) -> List[RunResponse]:
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ProjectRun)
        .where(ProjectRun.project_id == project_id)
        .order_by(ProjectRun.started_at.desc())
        .limit(limit)
    )
    return [serialize_run(r) for r in res.scalars().all()]
