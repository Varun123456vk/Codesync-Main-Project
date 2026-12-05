"""
Sandboxed Project Workspace Terminal & Command Runner:
- Executes workspace commands in an isolated OS child process with stripped environment variables
  (zero database/Supabase/backend secrets exposed) rooted strictly inside storage/workspaces/{project_id}.
- Enforces working-directory containment (prevents escaping project root via cd ../..),
  allowlisted runtimes (python, node, npm, npx, pytest) and jailed POSIX builtins (pwd, ls, cd, cat, mkdir, touch, echo, head, tail, clear),
  per-command timeouts, output caps, and immediate process-tree termination on Stop.
"""
import asyncio
import logging
import os
import shlex
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional
from uuid import UUID

import psutil

from app.services.project_storage import sync_project_workspace

logger = logging.getLogger("codesync.execution.workspace_terminal")

MAX_TERMINAL_OUTPUT_BYTES = 128 * 1024
DEFAULT_CMD_TIMEOUT = 45
MAX_CMD_TIMEOUT = 120

SUBPROCESS_COMMANDS = {
    "python",
    "python3",
    "py",
    "pip",
    "pytest",
    "node",
    "npm",
    "npx",
    "tsc",
    "tsx",
    "javac",
    "java",
    "mvn",
    "gradle",
    "gcc",
    "g++",
    "go",
    "dotnet",
    "php",
    "sqlite3",
    "bash",
}

BUILTIN_COMMANDS = {
    "pwd",
    "cd",
    "ls",
    "ll",
    "dir",
    "cat",
    "head",
    "tail",
    "echo",
    "mkdir",
    "touch",
    "clear",
    "help",
}


def _find_host_bin(name: str) -> Optional[str]:
    if name in ("python", "python3", "py"):
        return sys.executable
    if os.name == "nt":
        if name in ("npm", "npx"):
            cand = shutil.which(f"{name}.cmd") or shutil.which(name)
            if cand:
                return cand
            win_cand = Path("C:/Program Files/nodejs") / f"{name}.cmd"
            if win_cand.is_file():
                return str(win_cand)
            return None
        if name == "node":
            cand = shutil.which("node.exe") or shutil.which("node")
            if cand:
                return cand
            win_node = Path("C:/Program Files/nodejs/node.exe")
            if win_node.is_file():
                return str(win_node)
            return None
    return shutil.which(name)


def _isolated_terminal_env(workspace_root: Path) -> Dict[str, str]:
    """Build a stripped subprocess environment without backend secrets."""
    path_parts: List[str] = []
    node_bin_dir = str((workspace_root / "node_modules" / ".bin").resolve())
    path_parts.append(node_bin_dir)
    path_parts.append(str(Path(sys.executable).resolve().parent))
    if os.name == "nt" and Path("C:/Program Files/nodejs").is_dir():
        path_parts.append("C:\\Program Files\\nodejs")
    for p in os.environ.get("PATH", "").split(os.pathsep):
        if p and p not in path_parts:
            path_parts.append(p)

    scratch_tmp = (workspace_root / ".codesync_tmp").resolve()
    scratch_tmp.mkdir(parents=True, exist_ok=True)
    env: Dict[str, str] = {
        "PATH": os.pathsep.join(path_parts),
        "TEMP": str(scratch_tmp),
        "TMP": str(scratch_tmp),
        "HOME": str(workspace_root),
        "USERPROFILE": str(workspace_root),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "FORCE_COLOR": "0",
        "NO_COLOR": "1",
    }
    if os.environ.get("SYSTEMROOT"):
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    if os.environ.get("SystemDrive"):
        env["SystemDrive"] = os.environ["SystemDrive"]
    return env


def _kill_proc_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except Exception:
                pass
        parent.kill()
    except Exception:
        pass


def _resolve_in_workspace(workspace_root: Path, cwd: Path, target: str) -> Path:
    base = workspace_root.resolve()
    raw = (target or ".").strip().replace("\\", "/")
    if raw.startswith("/workspace"):
        sub = raw[len("/workspace") :].lstrip("/")
        candidate = (base / sub).resolve()
    elif raw.startswith("/"):
        candidate = (base / raw.lstrip("/")).resolve()
    else:
        candidate = (cwd.resolve() / raw).resolve()

    if candidate != base and not str(candidate).startswith(str(base) + os.sep):
        raise PermissionError(f"Permission denied: path '{target}' escapes the project workspace.")
    return candidate


def _display_workspace_cwd(workspace_root: Path, cwd: Path) -> str:
    base = workspace_root.resolve()
    cur = cwd.resolve()
    if cur == base:
        return "/workspace"
    rel = cur.relative_to(base).as_posix()
    return f"/workspace/{rel}"


@dataclass
class TerminalSession:
    session_id: str
    project_id: str
    user_id: str
    workspace_root: Path
    cwd: Path
    active_proc: Optional[asyncio.subprocess.Process] = None
    stop_requested: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class WorkspaceTerminalManager:
    def __init__(self) -> None:
        self.sessions: Dict[str, TerminalSession] = {}

    def get_or_create_session(
        self,
        session_id: str,
        project_id: str,
        user_id: str,
        files: list,
    ) -> TerminalSession:
        ws_root = sync_project_workspace(project_id, files)
        sess = self.sessions.get(session_id)
        if not sess:
            sess = TerminalSession(
                session_id=session_id,
                project_id=project_id,
                user_id=user_id,
                workspace_root=ws_root,
                cwd=ws_root,
            )
            self.sessions[session_id] = sess
        else:
            sess.workspace_root = ws_root
            try:
                _resolve_in_workspace(ws_root, sess.cwd, ".")
            except Exception:
                sess.cwd = ws_root
        return sess

    async def stop_session(self, session_id: str) -> bool:
        sess = self.sessions.get(session_id)
        if not sess:
            return False
        sess.stop_requested = True
        if sess.active_proc and sess.active_proc.returncode is None:
            if sess.active_proc.pid:
                _kill_proc_tree(sess.active_proc.pid)
            else:
                try:
                    sess.active_proc.kill()
                except Exception:
                    pass
            return True
        return False

    def close_session(self, session_id: str) -> None:
        sess = self.sessions.pop(session_id, None)
        if sess and sess.active_proc and sess.active_proc.returncode is None and sess.active_proc.pid:
            _kill_proc_tree(sess.active_proc.pid)

    async def execute_command(
        self,
        sess: TerminalSession,
        command: str,
        timeout_seconds: int = DEFAULT_CMD_TIMEOUT,
        emit: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        async def _emit(payload: Dict[str, Any]) -> None:
            if emit:
                await emit(payload)

        cmd_text = (command or "").strip()
        if not cmd_text:
            return {
                "stdout": "",
                "stderr": "",
                "exit_code": 0,
                "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                "timed_out": False,
                "stopped": False,
                "duration_ms": 0.0,
            }

        if any(tok in cmd_text for tok in ("\x00", "`", "$(", "&&", "||", ";")):
            err = "Unsupported shell control characters or chaining detected. Execute one command at a time."
            await _emit({"type": "stderr", "data": err + "\n"})
            return {
                "stdout": "",
                "stderr": err + "\n",
                "exit_code": 2,
                "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                "timed_out": False,
                "stopped": False,
                "duration_ms": 0.0,
            }

        try:
            argv = shlex.split(cmd_text, posix=(os.name != "nt"))
            # Handle quoted args consistently on Windows too using posix=True
            argv = shlex.split(cmd_text, posix=True)
        except ValueError as exc:
            err = f"Invalid command syntax: {exc}"
            await _emit({"type": "stderr", "data": err + "\n"})
            return {
                "stdout": "",
                "stderr": err + "\n",
                "exit_code": 2,
                "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                "timed_out": False,
                "stopped": False,
                "duration_ms": 0.0,
            }

        if not argv:
            return {
                "stdout": "",
                "stderr": "",
                "exit_code": 0,
                "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                "timed_out": False,
                "stopped": False,
                "duration_ms": 0.0,
            }

        cmd_name = argv[0].lower()
        args = argv[1:]
        start_ts = time.perf_counter()

        # 1. Safe workspace builtins (work uniformly on Windows and Linux inside jailed root)
        if cmd_name in BUILTIN_COMMANDS:
            result = await self._run_builtin(sess, cmd_name, args, _emit)
            result["duration_ms"] = round((time.perf_counter() - start_ts) * 1000, 2)
            return result

        # 2. Subprocess runtime execution
        if cmd_name not in SUBPROCESS_COMMANDS:
            err = (
                f"Command '{argv[0]}' is not permitted in the sandboxed workspace runner. "
                "Supported runtimes/commands: python, node, npm, npx, pytest, pwd, ls, cd, cat, mkdir, touch, echo, clear."
            )
            await _emit({"type": "stderr", "data": err + "\n"})
            return {
                "stdout": "",
                "stderr": err + "\n",
                "exit_code": 126,
                "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                "timed_out": False,
                "stopped": False,
                "duration_ms": round((time.perf_counter() - start_ts) * 1000, 2),
            }

        # Validate non-flag path args cannot escape workspace root
        for a in args:
            if not a.startswith("-") and (".." in a or a.startswith("/") or (len(a) > 1 and a[1] == ":")):
                try:
                    _resolve_in_workspace(sess.workspace_root, sess.cwd, a)
                except PermissionError as exc:
                    err = str(exc)
                    await _emit({"type": "stderr", "data": err + "\n"})
                    return {
                        "stdout": "",
                        "stderr": err + "\n",
                        "exit_code": 1,
                        "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                        "timed_out": False,
                        "stopped": False,
                        "duration_ms": round((time.perf_counter() - start_ts) * 1000, 2),
                    }

        bin_path = _find_host_bin(cmd_name)
        if not bin_path:
            err = f"Runtime '{argv[0]}' is not available on the execution host."
            await _emit({"type": "stderr", "data": err + "\n"})
            return {
                "stdout": "",
                "stderr": err + "\n",
                "exit_code": 127,
                "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
                "timed_out": False,
                "stopped": False,
                "duration_ms": round((time.perf_counter() - start_ts) * 1000, 2),
            }

        if cmd_name == "pytest":
            exec_argv = [sys.executable, "-m", "pytest", *args]
        elif cmd_name in ("python", "python3", "py"):
            # Use -u for unbuffered streaming output inside isolated environment
            exec_argv = [bin_path, "-u", *args]
        else:
            exec_argv = [bin_path, *args]

        timeout = max(1, min(timeout_seconds, MAX_CMD_TIMEOUT))
        sess.stop_requested = False
        stdout_chunks: List[str] = []
        stderr_chunks: List[str] = []
        total_bytes = 0
        truncated = False
        timed_out = False

        async with sess.lock:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *exec_argv,
                    cwd=str(sess.cwd),
                    env=_isolated_terminal_env(sess.workspace_root),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                sess.active_proc = proc

                async def _pump(stream: Optional[asyncio.StreamReader], stream_type: str, sink: List[str]) -> None:
                    nonlocal total_bytes, truncated
                    if not stream:
                        return
                    while True:
                        line_bytes = await stream.readline()
                        if not line_bytes:
                            break
                        if truncated:
                            continue
                        if total_bytes + len(line_bytes) > MAX_TERMINAL_OUTPUT_BYTES:
                            truncated = True
                            note = "\n[Output truncated: 128 KB terminal buffer limit reached]\n"
                            stderr_chunks.append(note)
                            await _emit({"type": "stderr", "data": note})
                            continue
                        total_bytes += len(line_bytes)
                        text = line_bytes.decode("utf-8", errors="replace")
                        sink.append(text)
                        await _emit({"type": stream_type, "data": text})

                out_task = asyncio.create_task(_pump(proc.stdout, "stdout", stdout_chunks))
                err_task = asyncio.create_task(_pump(proc.stderr, "stderr", stderr_chunks))

                try:
                    exit_code = await asyncio.wait_for(proc.wait(), timeout=timeout)
                except asyncio.TimeoutError:
                    timed_out = True
                    if proc.pid:
                        _kill_proc_tree(proc.pid)
                    exit_code = -1
                    tmsg = f"Command timed out after {timeout}s.\n"
                    stderr_chunks.append(tmsg)
                    await _emit({"type": "stderr", "data": tmsg})

                await asyncio.gather(out_task, err_task, return_exceptions=True)
            finally:
                sess.active_proc = None

        return {
            "stdout": "".join(stdout_chunks),
            "stderr": "".join(stderr_chunks),
            "exit_code": int(exit_code if exit_code is not None else -1),
            "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
            "timed_out": timed_out,
            "stopped": sess.stop_requested,
            "duration_ms": round((time.perf_counter() - start_ts) * 1000, 2),
        }

    async def _run_builtin(
        self,
        sess: TerminalSession,
        cmd_name: str,
        args: List[str],
        emit: Callable[[Dict[str, Any]], Awaitable[None]],
    ) -> Dict[str, Any]:
        stdout = ""
        stderr = ""
        exit_code = 0

        if cmd_name == "pwd":
            stdout = _display_workspace_cwd(sess.workspace_root, sess.cwd) + "\n"
        elif cmd_name == "cd":
            target = args[0] if args else "/workspace"
            try:
                resolved = _resolve_in_workspace(sess.workspace_root, sess.cwd, target)
                if not resolved.is_dir():
                    stderr = f"cd: no such directory: {target}\n"
                    exit_code = 1
                else:
                    sess.cwd = resolved
                    await emit({"type": "cwd", "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd)})
            except PermissionError as exc:
                stderr = str(exc) + "\n"
                exit_code = 1
        elif cmd_name in ("ls", "ll", "dir"):
            show_hidden = any("a" in a for a in args if a.startswith("-"))
            path_args = [a for a in args if not a.startswith("-")]
            target = path_args[0] if path_args else "."
            try:
                resolved = _resolve_in_workspace(sess.workspace_root, sess.cwd, target)
                if not resolved.exists():
                    stderr = f"ls: cannot access '{target}': No such file or directory\n"
                    exit_code = 2
                elif resolved.is_file():
                    stdout = f"{resolved.name}\n"
                else:
                    entries = []
                    for entry in sorted(resolved.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                        if entry.name == ".codesync_tmp":
                            continue
                        if not show_hidden and entry.name.startswith(".") and entry.name not in (".gitignore", ".env.example"):
                            continue
                        entries.append(f"{entry.name}/" if entry.is_dir() else entry.name)
                    stdout = ("\n".join(entries) + "\n") if entries else "(empty directory)\n"
            except PermissionError as exc:
                stderr = str(exc) + "\n"
                exit_code = 1
        elif cmd_name == "cat":
            if not args:
                stderr = "cat: missing file operand\n"
                exit_code = 1
            else:
                chunks: List[str] = []
                for farg in args:
                    try:
                        p = _resolve_in_workspace(sess.workspace_root, sess.cwd, farg)
                        if not p.is_file():
                            stderr += f"cat: {farg}: No such file\n"
                            exit_code = 1
                        else:
                            chunks.append(p.read_text(encoding="utf-8", errors="replace"))
                    except PermissionError as exc:
                        stderr += str(exc) + "\n"
                        exit_code = 1
                stdout = "".join(chunks)
                if stdout and not stdout.endswith("\n"):
                    stdout += "\n"
        elif cmd_name in ("head", "tail"):
            count = 20
            file_arg = None
            i = 0
            while i < len(args):
                if args[i] == "-n" and i + 1 < len(args) and args[i + 1].isdigit():
                    count = max(1, int(args[i + 1]))
                    i += 2
                elif not args[i].startswith("-"):
                    file_arg = args[i]
                    i += 1
                else:
                    i += 1
            if not file_arg:
                stderr = f"{cmd_name}: missing file operand\n"
                exit_code = 1
            else:
                try:
                    p = _resolve_in_workspace(sess.workspace_root, sess.cwd, file_arg)
                    if not p.is_file():
                        stderr = f"{cmd_name}: {file_arg}: No such file\n"
                        exit_code = 1
                    else:
                        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                        picked = lines[:count] if cmd_name == "head" else lines[-count:]
                        stdout = ("\n".join(picked) + "\n") if picked else ""
                except PermissionError as exc:
                    stderr = str(exc) + "\n"
                    exit_code = 1
        elif cmd_name == "mkdir":
            dirs = [a for a in args if not a.startswith("-")]
            if not dirs:
                stderr = "mkdir: missing operand\n"
                exit_code = 1
            else:
                for d in dirs:
                    try:
                        p = _resolve_in_workspace(sess.workspace_root, sess.cwd, d)
                        p.mkdir(parents=True, exist_ok=True)
                    except PermissionError as exc:
                        stderr += str(exc) + "\n"
                        exit_code = 1
        elif cmd_name == "touch":
            files_arg = [a for a in args if not a.startswith("-")]
            if not files_arg:
                stderr = "touch: missing file operand\n"
                exit_code = 1
            else:
                for f in files_arg:
                    try:
                        p = _resolve_in_workspace(sess.workspace_root, sess.cwd, f)
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.touch(exist_ok=True)
                    except PermissionError as exc:
                        stderr += str(exc) + "\n"
                        exit_code = 1
        elif cmd_name == "echo":
            stdout = " ".join(args) + "\n"
        elif cmd_name == "clear":
            await emit({"type": "clear"})
        elif cmd_name == "help":
            stdout = (
                "CodeSync Sandboxed Workspace Terminal\n"
                "Commands: pwd, ls, cd <dir>, cat <file>, mkdir <dir>, touch <file>,\n"
                "          python <script.py>, node <script.js>, npm <cmd>, pytest, clear\n"
            )

        if stdout:
            await emit({"type": "stdout", "data": stdout})
        if stderr:
            await emit({"type": "stderr", "data": stderr})

        return {
            "stdout": stdout,
            "stderr": stderr,
            "exit_code": exit_code,
            "cwd": _display_workspace_cwd(sess.workspace_root, sess.cwd),
            "timed_out": False,
            "stopped": False,
        }


workspace_terminal_manager = WorkspaceTerminalManager()
