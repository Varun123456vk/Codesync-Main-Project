"""
Isolated Python Execution and Step-Through Debugging Service.
Runs project files in a clean temporary directory using a separate Python subprocess
with stripped environment variables and strict timeouts.
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

import psutil

from app.core.config import settings
from app.models.debug_session import DebugStatus

WORKER_SCRIPT = str(Path(__file__).resolve().parent / "debug_worker.py")


def _isolated_env() -> dict[str, str]:
    """Build a stripped subprocess environment without backend secrets."""
    return {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "TEMP": tempfile.gettempdir(),
        "TMP": tempfile.gettempdir(),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _write_project_snapshot(files: list[tuple[str, str]]) -> str:
    """Materialize project files inside an isolated temporary directory."""
    workdir = tempfile.mkdtemp(prefix="codesync_run_")
    base = Path(workdir).resolve()
    for rel_path, content in files:
        clean = rel_path.lstrip("/\\")
        target = (base / clean).resolve()
        if not str(target).startswith(str(base)):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return workdir


def _kill_process_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
        for child in parent.children(recursive=True):
            child.kill()
        parent.kill()
    except Exception:
        pass


async def run_python_isolated(
    files: list[tuple[str, str]],
    entry_path: str,
    timeout_seconds: Optional[int] = None,
) -> dict[str, Any]:
    """Execute a Python file from the project inside an isolated subprocess with timeout."""
    timeout = timeout_seconds or settings.EXECUTION_TIMEOUT_SECONDS
    workdir = _write_project_snapshot(files)
    entry_abs = str((Path(workdir) / entry_path.lstrip("/\\")).resolve())
    start_ts = time.perf_counter()

    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            entry_abs,
            cwd=workdir,
            env=_isolated_env(),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            elapsed_ms = round((time.perf_counter() - start_ts) * 1000, 2)
            return {
                "exit_code": proc.returncode or 0,
                "stdout": stdout_b.decode("utf-8", errors="replace"),
                "stderr": stderr_b.decode("utf-8", errors="replace"),
                "execution_ms": elapsed_ms,
                "timed_out": False,
            }
        except asyncio.TimeoutError:
            if proc.pid:
                _kill_process_tree(proc.pid)
            elapsed_ms = round((time.perf_counter() - start_ts) * 1000, 2)
            return {
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Execution timed out after {timeout}s.",
                "execution_ms": elapsed_ms,
                "timed_out": True,
            }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@dataclass
class LiveDebugProcess:
    session_id: UUID
    workdir: str
    proc: asyncio.subprocess.Process
    status: DebugStatus = DebugStatus.RUNNING
    current_line: Optional[int] = None
    output_lines: List[str] = field(default_factory=list)
    variables: Dict[str, Any] = field(default_factory=dict)
    call_stack: List[Dict[str, Any]] = field(default_factory=list)
    breakpoints: List[int] = field(default_factory=list)
    event_cond: asyncio.Condition = field(default_factory=asyncio.Condition)
    reader_task: Optional[asyncio.Task] = None


class DebugProcessManager:
    """Manages active isolated Python debug subprocesses."""

    def __init__(self) -> None:
        self.processes: Dict[UUID, LiveDebugProcess] = {}

    async def start_session(
        self,
        session_id: UUID,
        files: list[tuple[str, str]],
        entry_path: str,
        breakpoints: list[int],
    ) -> LiveDebugProcess:
        workdir = _write_project_snapshot(files)
        entry_abs = str((Path(workdir) / entry_path.lstrip("/\\")).resolve())

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            WORKER_SCRIPT,
            workdir,
            entry_abs,
            json.dumps(breakpoints),
            cwd=workdir,
            env=_isolated_env(),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        live = LiveDebugProcess(
            session_id=session_id,
            workdir=workdir,
            proc=proc,
            breakpoints=list(breakpoints),
            output_lines=[
                f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] [INFO] Debug session started (PID: {proc.pid}).",
                f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] [DEBUG] Target: {entry_path}",
            ],
        )
        self.processes[session_id] = live
        live.reader_task = asyncio.create_task(self._read_loop(live))

        # Wait briefly for initial pause / completion event
        async with live.event_cond:
            try:
                await asyncio.wait_for(
                    live.event_cond.wait_for(
                        lambda: live.status in (DebugStatus.PAUSED, DebugStatus.COMPLETED, DebugStatus.ERROR, DebugStatus.STOPPED)
                    ),
                    timeout=2.0,
                )
            except asyncio.TimeoutError:
                pass
        return live

    async def _read_loop(self, live: LiveDebugProcess) -> None:
        assert live.proc.stdout is not None
        try:
            while True:
                raw = await live.proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    evt = json.loads(line)
                except Exception:
                    live.output_lines.append(line)
                    continue

                etype = evt.get("event")
                ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
                async with live.event_cond:
                    if etype == "paused":
                        live.status = DebugStatus.PAUSED
                        live.current_line = evt.get("line")
                        live.variables = evt.get("variables", {})
                        live.call_stack = evt.get("call_stack", [])
                        live.output_lines.append(
                            f"[{ts}] [DEBUG] Breakpoint/Step paused at {evt.get('file')}:{evt.get('line')}"
                        )
                    elif etype == "output":
                        text = evt.get("text", "").rstrip("\r\n")
                        if text:
                            live.output_lines.append(f"[{ts}] [STDOUT] {text}")
                    elif etype == "eval_result":
                        if "error" in evt:
                            live.output_lines.append(f"[{ts}] [EVAL ERROR] {evt['error']}")
                        else:
                            live.output_lines.append(f"[{ts}] [EVAL] > {evt['expression']} => {evt['result']}")
                    elif etype == "completed":
                        live.status = DebugStatus.COMPLETED
                        live.current_line = None
                        live.output_lines.append(f"[{ts}] [INFO] Process completed with exit code 0.")
                    elif etype == "stopped":
                        live.status = DebugStatus.STOPPED
                        live.current_line = None
                        live.output_lines.append(f"[{ts}] [INFO] Debug session stopped.")
                    elif etype == "error":
                        live.status = DebugStatus.ERROR
                        live.output_lines.append(f"[{ts}] [ERROR] {evt.get('traceback', '')}")
                    live.event_cond.notify_all()
        finally:
            if live.proc.returncode is None:
                try:
                    await asyncio.wait_for(live.proc.wait(), timeout=0.5)
                except Exception:
                    pass
            if live.status == DebugStatus.RUNNING:
                async with live.event_cond:
                    live.status = DebugStatus.COMPLETED
                    live.event_cond.notify_all()

    async def send_action(self, session_id: UUID, action: str, **kwargs: Any) -> Optional[LiveDebugProcess]:
        live = self.processes.get(session_id)
        if not live or live.proc.returncode is not None or not live.proc.stdin:
            return live

        if action == "stop":
            try:
                live.proc.stdin.write((json.dumps({"action": "stop"}) + "\n").encode("utf-8"))
                await live.proc.stdin.drain()
            except Exception:
                pass
            if live.proc.pid:
                _kill_process_tree(live.proc.pid)
            live.status = DebugStatus.STOPPED
            live.current_line = None
            shutil.rmtree(live.workdir, ignore_errors=True)
            return live

        if action == "pause":
            # Signal state paused cleanly if running
            live.status = DebugStatus.PAUSED
            return live

        payload = {"action": action, **kwargs}
        prev_len = len(live.output_lines)
        if action in ("continue", "step_over", "step_into", "step_out"):
            async with live.event_cond:
                live.status = DebugStatus.RUNNING

        live.proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
        await live.proc.stdin.drain()

        async with live.event_cond:
            try:
                if action in ("continue", "step_over", "step_into", "step_out"):
                    await asyncio.wait_for(
                        live.event_cond.wait_for(
                            lambda: live.status in (DebugStatus.PAUSED, DebugStatus.COMPLETED, DebugStatus.ERROR, DebugStatus.STOPPED)
                        ),
                        timeout=3.0,
                    )
                else:
                    await asyncio.wait_for(
                        live.event_cond.wait_for(lambda: len(live.output_lines) > prev_len),
                        timeout=2.0,
                    )
            except asyncio.TimeoutError:
                pass
        return live

    async def cleanup_session(self, session_id: UUID) -> None:
        live = self.processes.pop(session_id, None)
        if not live:
            return
        if live.proc.pid and live.proc.returncode is None:
            _kill_process_tree(live.proc.pid)
        if live.reader_task and not live.reader_task.done():
            live.reader_task.cancel()
        shutil.rmtree(live.workdir, ignore_errors=True)


debug_manager = DebugProcessManager()
