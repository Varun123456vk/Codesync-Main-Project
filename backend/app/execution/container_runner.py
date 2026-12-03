"""
Container Runner: materializes project files into a temporary directory,
executes the hardened Docker container, streams bounded stdout/stderr,
enforces timeouts/cancellations, and cleans up resources.
"""
import asyncio
import logging
import tempfile
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Set
from uuid import UUID

from fastapi import WebSocket
from sqlalchemy import select

from app.db.database import AsyncSessionLocal
from app.execution.cleanup import force_remove_container, remove_temp_workdir
from app.execution.config import execution_config
from app.execution.run_models import ProjectRun, RunStatus
from app.execution.sandbox_manager import build_docker_run_command, is_docker_available

logger = logging.getLogger("codesync.execution.runner")


@dataclass
class ActiveRunState:
    run_id: UUID
    project_id: UUID
    container_name: str
    workdir: str
    proc: Optional[asyncio.subprocess.Process] = None
    stop_requested: bool = False
    timed_out: bool = False
    total_output_bytes: int = 0
    truncated: bool = False
    history: Deque[Dict[str, Any]] = field(default_factory=lambda: deque(maxlen=400))
    subscribers: Set[WebSocket] = field(default_factory=set)
    task: Optional[asyncio.Task] = None


class ContainerRunner:
    """Manages live Docker sandbox container runs and WebSocket output streaming."""

    def __init__(self) -> None:
        self.runs: Dict[UUID, ActiveRunState] = {}
        self._lock = asyncio.Lock()

    def write_temp_workspace(self, safe_files: list[tuple[str, str]]) -> str:
        workdir = tempfile.mkdtemp(prefix="codesync_docker_")
        base = Path(workdir).resolve()
        for rel_path, content in safe_files:
            target = (base / rel_path).resolve()
            if not str(target).startswith(str(base)):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return workdir

    async def subscribe(self, run_id: UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        state = self.runs.get(run_id)
        if not state:
            return
        history_copy = list(state.history)
        state.subscribers.add(websocket)
        for event in history_copy:
            try:
                await websocket.send_json(event)
            except Exception:
                break

    def unsubscribe(self, run_id: UUID, websocket: WebSocket) -> None:
        state = self.runs.get(run_id)
        if state:
            state.subscribers.discard(websocket)

    async def emit_event(self, state: ActiveRunState, event: Dict[str, Any]) -> None:
        state.history.append(event)
        peers = list(state.subscribers)
        for ws in peers:
            try:
                await ws.send_json(event)
            except Exception:
                state.subscribers.discard(ws)

    async def _update_run_db(
        self,
        run_id: UUID,
        status: RunStatus,
        exit_code: Optional[int] = None,
        error_message: Optional[str] = None,
        duration_ms: Optional[float] = None,
    ) -> None:
        async with AsyncSessionLocal() as db:
            res = await db.execute(select(ProjectRun).where(ProjectRun.id == run_id))
            run = res.scalar_one_or_none()
            if not run:
                return
            run.status = status.value
            if exit_code is not None:
                run.exit_code = exit_code
            if error_message is not None:
                run.error_message = error_message
            if duration_ms is not None:
                run.duration_ms = duration_ms
            if status in (
                RunStatus.COMPLETED,
                RunStatus.FAILED,
                RunStatus.STOPPED,
                RunStatus.TIMED_OUT,
            ):
                run.completed_at = datetime.now(timezone.utc)
            await db.commit()

    async def launch_run(
        self,
        run_id: UUID,
        project_id: UUID,
        safe_files: list[tuple[str, str]],
        entry_file: str,
        timeout_seconds: int,
    ) -> ActiveRunState:
        workdir = self.write_temp_workspace(safe_files)
        container_name = f"codesync-run-{str(run_id).replace('-', '')[:16]}"
        state = ActiveRunState(
            run_id=run_id,
            project_id=project_id,
            container_name=container_name,
            workdir=workdir,
        )
        self.runs[run_id] = state
        state.task = asyncio.create_task(
            self._execute_container(state, entry_file, timeout_seconds)
        )
        return state

    async def _stream_pipe(
        self,
        state: ActiveRunState,
        stream: Optional[asyncio.StreamReader],
        event_type: str,
    ) -> None:
        if stream is None:
            return
        while True:
            chunk = await stream.readline()
            if not chunk:
                break
            if state.truncated:
                continue
            if state.total_output_bytes + len(chunk) > execution_config.max_output_bytes:
                remaining = max(0, execution_config.max_output_bytes - state.total_output_bytes)
                if remaining > 0:
                    text = chunk[:remaining].decode("utf-8", errors="replace")
                    await self.emit_event(
                        state,
                        {"type": event_type, "run_id": str(state.run_id), "data": text},
                    )
                state.total_output_bytes = execution_config.max_output_bytes
                state.truncated = True
                await self.emit_event(
                    state,
                    {
                        "type": "stderr",
                        "run_id": str(state.run_id),
                        "data": "\n[Output truncated: 64 KB buffer limit reached]\n",
                    },
                )
                continue

            state.total_output_bytes += len(chunk)
            text = chunk.decode("utf-8", errors="replace")
            await self.emit_event(
                state,
                {"type": event_type, "run_id": str(state.run_id), "data": text},
            )

    async def _execute_container(
        self,
        state: ActiveRunState,
        entry_file: str,
        timeout_seconds: int,
    ) -> None:
        start_ts = time.perf_counter()
        try:
            await self._update_run_db(state.run_id, RunStatus.PREPARING)
            await self.emit_event(
                state,
                {"type": "status", "run_id": str(state.run_id), "status": RunStatus.PREPARING.value},
            )

            docker_ok, docker_msg = is_docker_available()
            if not docker_ok:
                elapsed = round((time.perf_counter() - start_ts) * 1000, 2)
                await self._update_run_db(
                    state.run_id,
                    RunStatus.FAILED,
                    exit_code=-1,
                    error_message=docker_msg,
                    duration_ms=elapsed,
                )
                await self.emit_event(
                    state,
                    {"type": "stderr", "run_id": str(state.run_id), "data": f"{docker_msg}\n"},
                )
                await self.emit_event(
                    state,
                    {
                        "type": "status",
                        "run_id": str(state.run_id),
                        "status": RunStatus.FAILED.value,
                        "error": docker_msg,
                    },
                )
                return

            cmd = build_docker_run_command(state.container_name, state.workdir, entry_file)
            state.proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            await self._update_run_db(state.run_id, RunStatus.RUNNING)
            await self.emit_event(
                state,
                {"type": "status", "run_id": str(state.run_id), "status": RunStatus.RUNNING.value},
            )

            stdout_task = asyncio.create_task(
                self._stream_pipe(state, state.proc.stdout, "stdout")
            )
            stderr_task = asyncio.create_task(
                self._stream_pipe(state, state.proc.stderr, "stderr")
            )

            try:
                exit_code = await asyncio.wait_for(state.proc.wait(), timeout=timeout_seconds)
            except asyncio.TimeoutError:
                state.timed_out = True
                await force_remove_container(state.container_name)
                try:
                    state.proc.kill()
                except Exception:
                    pass
                await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)
                elapsed = round((time.perf_counter() - start_ts) * 1000, 2)
                msg = f"Execution timed out after {timeout_seconds}s."
                await self._update_run_db(
                    state.run_id,
                    RunStatus.TIMED_OUT,
                    exit_code=-1,
                    error_message=msg,
                    duration_ms=elapsed,
                )
                await self.emit_event(
                    state,
                    {"type": "timeout", "run_id": str(state.run_id), "data": msg},
                )
                return

            await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)
            elapsed = round((time.perf_counter() - start_ts) * 1000, 2)

            if state.stop_requested:
                await self._update_run_db(
                    state.run_id,
                    RunStatus.STOPPED,
                    exit_code=exit_code,
                    duration_ms=elapsed,
                )
                await self.emit_event(
                    state,
                    {"type": "stopped", "run_id": str(state.run_id)},
                )
            elif exit_code == 0:
                await self._update_run_db(
                    state.run_id,
                    RunStatus.COMPLETED,
                    exit_code=0,
                    duration_ms=elapsed,
                )
                await self.emit_event(
                    state,
                    {"type": "completed", "run_id": str(state.run_id), "exit_code": 0},
                )
            else:
                await self._update_run_db(
                    state.run_id,
                    RunStatus.FAILED,
                    exit_code=exit_code,
                    error_message=f"Process exited with non-zero code {exit_code}.",
                    duration_ms=elapsed,
                )
                await self.emit_event(
                    state,
                    {"type": "completed", "run_id": str(state.run_id), "exit_code": exit_code},
                )
        except Exception as exc:
            logger.exception("Sandbox execution error for run %s", state.run_id)
            elapsed = round((time.perf_counter() - start_ts) * 1000, 2)
            err = f"Sandbox execution error: {exc}"
            await self._update_run_db(
                state.run_id,
                RunStatus.FAILED,
                exit_code=-1,
                error_message=err,
                duration_ms=elapsed,
            )
            await self.emit_event(
                state,
                {"type": "stderr", "run_id": str(state.run_id), "data": err + "\n"},
            )
            await self.emit_event(
                state,
                {"type": "status", "run_id": str(state.run_id), "status": RunStatus.FAILED.value, "error": err},
            )
        finally:
            await force_remove_container(state.container_name)
            remove_temp_workdir(state.workdir)

    async def stop_run(self, run_id: UUID) -> None:
        state = self.runs.get(run_id)
        if not state:
            return
        state.stop_requested = True
        await force_remove_container(state.container_name)
        if state.proc and state.proc.returncode is None:
            try:
                state.proc.kill()
            except Exception:
                pass


container_runner = ContainerRunner()
