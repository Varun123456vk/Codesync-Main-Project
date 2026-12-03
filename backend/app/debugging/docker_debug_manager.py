"""
Collaborative Docker Node.js Debugging Manager.
Executes user JavaScript code strictly inside isolated Docker containers with
Node.js Inspector (`--inspect-brk=0.0.0.0:9229`), bound only to host loopback 127.0.0.1.
Enforces strict session ownership while broadcasting state to project collaborators.
"""
import asyncio
import difflib
import logging
import re
import socket
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException

from app.debugging.cdp_client import NodeCDPClient
from app.execution.cleanup import force_remove_container, remove_temp_workdir
from app.execution.config import execution_config
from app.execution.sandbox_manager import (
    is_docker_available,
    validate_project_bundle,
    validate_safe_relative_path,
)
from app.models.file import compute_sha256
from app.services.collab_manager import collab_manager

logger = logging.getLogger("codesync.debugging.manager")

ALLOWED_JS_EXTENSIONS = (".js", ".mjs", ".cjs")


def _allocate_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def build_docker_debug_command(
    container_name: str,
    workdir: str,
    entry_file: str,
    host_cdp_port: int,
) -> List[str]:
    """
    Construct a hardened Docker container command for Node.js Inspector debugging.
    Binds CDP port 9229 strictly to 127.0.0.1 on the host while preserving non-root user,
    dropped capabilities, read-only rootfs/workspace mount, and memory/CPU/PID limits.
    """
    return [
        "docker",
        "run",
        "--rm",
        "--init",
        "--name",
        container_name,
        "-p",
        f"127.0.0.1:{host_cdp_port}:9229",
        f"--memory={execution_config.memory_limit}",
        f"--memory-swap={execution_config.memory_limit}",
        f"--cpus={execution_config.cpu_limit}",
        f"--pids-limit={execution_config.pids_limit}",
        "--user=10001:10001",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=32m",
        "-e",
        "NODE_ENV=production",
        "-e",
        "HOME=/tmp",
        "-v",
        f"{workdir}:/workspace:ro",
        "-w",
        "/workspace",
        execution_config.sandbox_image,
        "node",
        "--inspect-brk=0.0.0.0:9229",
        entry_file,
    ]


def normalize_container_url_to_rel_path(url_or_path: str) -> str:
    """Map container file:// or /workspace/<rel_path> URLs back to project relative paths."""
    raw = (url_or_path or "").strip()
    if raw.startswith("file://"):
        raw = raw[7:]
    raw = raw.replace("\\", "/")
    if raw.startswith("/workspace/"):
        raw = raw[len("/workspace/"):]
    return raw.lstrip("/")


def build_cdp_url_regex(rel_path: str) -> str:
    clean = validate_safe_relative_path(rel_path)
    escaped = re.escape(clean)
    return f"^(file://)?/workspace/{escaped}$"


def compute_line_change_range(old_text: str, new_text: str) -> Optional[Dict[str, int]]:
    """Return 1-based inclusive changed line range between original and modified source text."""
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    min_line: Optional[int] = None
    max_line: Optional[int] = None
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        start = j1 + 1
        end = max(start, j2)
        if tag == "delete":
            start = max(1, min(i1 + 1, len(new_lines) or 1))
            end = max(start, i2)
        min_line = start if min_line is None else min(min_line, start)
        max_line = end if max_line is None else max(max_line, end)
    if min_line is None or max_line is None:
        return None
    return {"start_line": min_line, "end_line": max_line}


@dataclass
class CollaborativeDebugSession:
    session_id: str
    project_id: str
    owner_user_id: str
    owner_name: str
    entry_file: str
    container_name: str
    workdir: str
    host_cdp_port: int
    status: str = "starting"  # starting | running | paused | stopped | error
    current_file: Optional[str] = None
    current_line: Optional[int] = None
    selected_frame_id: Optional[str] = None
    error: Optional[str] = None
    proc: Optional[asyncio.subprocess.Process] = None
    cdp: Optional[NodeCDPClient] = None
    # (rel_path, 1-based line) -> {"verified": bool, "breakpoint_id": Optional[str]}
    breakpoints: Dict[Tuple[str, int], Dict[str, Any]] = field(default_factory=dict)
    script_paths: Dict[str, str] = field(default_factory=dict)
    raw_call_frames: List[Dict[str, Any]] = field(default_factory=list)
    call_stack: List[Dict[str, Any]] = field(default_factory=list)
    variables: List[Dict[str, Any]] = field(default_factory=list)
    stop_requested: bool = False
    awaiting_initial_brk: bool = True
    stdout_task: Optional[asyncio.Task] = None
    stderr_task: Optional[asyncio.Task] = None
    wait_task: Optional[asyncio.Task] = None
    # Phase 7: Source version snapshot & debounced change detection
    source_versions: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    file_id_to_path: Dict[str, str] = field(default_factory=dict)
    changed_files: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    is_stale: bool = False
    stale_since: Optional[str] = None
    notification_dismissed: bool = False
    debounce_tasks: Dict[str, asyncio.Task] = field(default_factory=dict)
    debounce_seconds: float = 0.5


class DockerDebugManager:
    """Manages active collaborative Node.js CDP debug sessions inside Docker."""

    def __init__(self) -> None:
        # project_id -> CollaborativeDebugSession
        self.sessions: Dict[str, CollaborativeDebugSession] = {}
        self._lock = asyncio.Lock()

    def write_temp_workspace(self, safe_files: list[tuple[str, str]]) -> str:
        workdir = tempfile.mkdtemp(prefix="codesync_dbg_")
        base = Path(workdir).resolve()
        for rel_path, content in safe_files:
            target = (base / rel_path).resolve()
            if not str(target).startswith(str(base)):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return workdir

    def get_session(self, project_id: str) -> Optional[CollaborativeDebugSession]:
        return self.sessions.get(project_id)

    def serialize_session_state(
        self,
        project_id: str,
        sess: Optional[CollaborativeDebugSession] = None,
        include_private: bool = True,
    ) -> Dict[str, Any]:
        s = sess or self.sessions.get(project_id)
        if not s:
            return {
                "active": False,
                "session_id": None,
                "project_id": project_id,
                "entry_file": None,
                "status": "idle",
                "owner_user_id": None,
                "owner_name": None,
                "current_file": None,
                "current_line": None,
                "selected_frame_id": None,
                "error": None,
                "breakpoints": [],
                "call_stack": [],
                "variables": [],
                "is_stale": False,
                "stale_since": None,
                "notification_dismissed": False,
                "changed_files": [],
                "tracked_file_count": 0,
            }
        return {
            "active": s.status in ("starting", "running", "paused"),
            "session_id": s.session_id,
            "project_id": s.project_id,
            "entry_file": s.entry_file,
            "status": s.status,
            "owner_user_id": s.owner_user_id,
            "owner_name": s.owner_name,
            "current_file": s.current_file,
            "current_line": s.current_line,
            "selected_frame_id": s.selected_frame_id,
            "error": s.error,
            "breakpoints": [
                {
                    "file_path": fp,
                    "line": ln,
                    "verified": meta.get("verified", True),
                    "breakpoint_id": meta.get("breakpoint_id"),
                }
                for (fp, ln), meta in sorted(s.breakpoints.items())
            ],
            "call_stack": list(s.call_stack),
            "variables": list(s.variables),
            "is_stale": bool(s.is_stale),
            "stale_since": s.stale_since,
            "notification_dismissed": bool(s.notification_dismissed) if include_private else False,
            "changed_files": list(s.changed_files.values()) if include_private else [],
            "tracked_file_count": len(s.source_versions),
        }

    async def _broadcast(self, project_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        await collab_manager.broadcast_project_event(
            project_id,
            {"type": event_type, "project_id": project_id, **payload},
        )

    async def _emit_console(
        self,
        project_id: str,
        stream: str,
        text: str,
    ) -> None:
        if not text:
            return
        await self._broadcast(
            project_id,
            "debug-console-output",
            {"stream": stream, "text": text},
        )

    async def _send_error(
        self,
        project_id: str,
        message: str,
        websocket: Any = None,
    ) -> None:
        payload = {"type": "debug-error", "project_id": project_id, "message": message}
        if websocket is not None:
            try:
                await websocket.send_json(payload)
                return
            except Exception:
                pass
        await collab_manager.broadcast_project_event(project_id, payload)

    async def _discover_cdp_ws_url(self, host_port: int, timeout_s: float = 6.0) -> str:
        deadline = asyncio.get_running_loop().time() + timeout_s
        url = f"http://127.0.0.1:{host_port}/json"
        last_err = "Inspector HTTP endpoint did not respond in time."
        async with httpx.AsyncClient(timeout=1.5) as client:
            while asyncio.get_running_loop().time() < deadline:
                try:
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        targets = resp.json()
                        if isinstance(targets, list) and targets:
                            ws_url = targets[0].get("webSocketDebuggerUrl")
                            if ws_url:
                                # Rewrite host/port strictly to loopback mapped host_port
                                ws_url = re.sub(
                                    r"^ws://[^/]+",
                                    f"ws://127.0.0.1:{host_port}",
                                    ws_url,
                                )
                                return ws_url
                except Exception as exc:
                    last_err = str(exc)
                await asyncio.sleep(0.12)
        raise RuntimeError(f"Unable to reach Node.js Inspector CDP endpoint: {last_err}")

    async def _send_to_owner(
        self,
        sess: CollaborativeDebugSession,
        event_type: str,
        payload: Dict[str, Any],
    ) -> None:
        await collab_manager.send_to_project_user(
            sess.project_id,
            sess.owner_user_id,
            {"type": event_type, "project_id": sess.project_id, **payload},
        )

    async def _broadcast_session_status(self, sess: Optional[CollaborativeDebugSession], project_id: str) -> None:
        if not sess:
            await self._broadcast(
                project_id,
                "debug-session-status",
                self.serialize_session_state(project_id, None, include_private=False),
            )
            return
        await collab_manager.broadcast_project_event(
            project_id,
            {
                "type": "debug-session-status",
                "project_id": project_id,
                **self.serialize_session_state(project_id, sess, include_private=False),
            },
            exclude_user_id=sess.owner_user_id,
        )
        await collab_manager.send_to_project_user(
            project_id,
            sess.owner_user_id,
            {
                "type": "debug-session-status",
                "project_id": project_id,
                **self.serialize_session_state(project_id, sess, include_private=True),
            },
        )

    async def start_session(
        self,
        project_id: str,
        owner_user_id: str,
        owner_name: str,
        files: list[tuple[str, str]],
        entry_file: str,
        initial_breakpoints: list[tuple[str, int]],
        requester_ws: Any = None,
        file_records: Optional[list[tuple[str, str, str]]] = None,
        debounce_seconds: float = 0.5,
    ) -> Optional[CollaborativeDebugSession]:
        async with self._lock:
            existing = self.sessions.get(project_id)
            if existing and existing.status in ("starting", "running", "paused"):
                await self._send_error(
                    project_id,
                    f"A debug session owned by {existing.owner_name} is already active in this project.",
                    requester_ws,
                )
                return None

        clean_entry = validate_safe_relative_path(entry_file)
        if not clean_entry.lower().endswith(ALLOWED_JS_EXTENSIONS):
            await self._send_error(
                project_id,
                "CDP debugging currently supports JavaScript files (.js, .mjs, .cjs).",
                requester_ws,
            )
            return None

        try:
            clean_entry, safe_files = validate_project_bundle(files, clean_entry)
        except HTTPException as exc:
            await self._send_error(project_id, str(exc.detail), requester_ws)
            return None

        docker_ok, docker_msg = is_docker_available()
        if not docker_ok:
            await self._send_error(
                project_id,
                f"Docker debug sandbox unavailable: {docker_msg}",
                requester_ws,
            )
            await self._broadcast(
                project_id,
                "debug-session-status",
                {
                    **self.serialize_session_state(project_id, None, include_private=False),
                    "status": "error",
                    "error": docker_msg,
                },
            )
            return None

        workdir = self.write_temp_workspace(safe_files)
        session_id = str(uuid4())
        container_name = f"codesync-dbg-{session_id.replace('-', '')[:14]}"
        host_port = _allocate_loopback_port()

        bp_map: Dict[Tuple[str, int], Dict[str, Any]] = {}
        for fp, ln in initial_breakpoints:
            try:
                safe_fp = validate_safe_relative_path(fp)
                if ln >= 1:
                    bp_map[(safe_fp, int(ln))] = {"verified": False, "breakpoint_id": None}
            except HTTPException:
                continue

        # Capture original SHA-256 content hashes for all source files in this debug session
        file_id_by_path: Dict[str, str] = {}
        file_id_to_path: Dict[str, str] = {}
        if file_records:
            for fid, fpath, _ in file_records:
                try:
                    cpath = validate_safe_relative_path(fpath)
                    file_id_by_path[cpath] = str(fid)
                    file_id_to_path[str(fid)] = cpath
                except HTTPException:
                    continue

        source_versions: Dict[str, Dict[str, Any]] = {}
        for rel_path, text_body in safe_files:
            digest = compute_sha256(text_body)
            source_versions[rel_path] = {
                "file_id": file_id_by_path.get(rel_path),
                "file_path": rel_path,
                "original_hash": digest,
                "original_content": text_body,
                "current_hash": digest,
                "last_notified_hash": digest,
            }

        sess = CollaborativeDebugSession(
            session_id=session_id,
            project_id=project_id,
            owner_user_id=owner_user_id,
            owner_name=owner_name,
            entry_file=clean_entry,
            container_name=container_name,
            workdir=workdir,
            host_cdp_port=host_port,
            status="starting",
            breakpoints=bp_map,
            source_versions=source_versions,
            file_id_to_path=file_id_to_path,
            debounce_seconds=max(0.05, float(debounce_seconds)),
        )
        self.sessions[project_id] = sess

        await self._broadcast_session_status(sess, project_id)
        await self._emit_console(
            project_id,
            "debugger",
            f"Launching Node.js Inspector in Docker sandbox for {clean_entry}...",
        )

        try:
            cmd = build_docker_debug_command(container_name, workdir, clean_entry, host_port)
            sess.proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            sess.stdout_task = asyncio.create_task(
                self._stream_process_pipe(sess, sess.proc.stdout, "stdout")
            )
            sess.stderr_task = asyncio.create_task(
                self._stream_process_pipe(sess, sess.proc.stderr, "stderr")
            )

            ws_url = await self._discover_cdp_ws_url(host_port)
            cdp = NodeCDPClient(
                ws_url,
                on_event=lambda m, p: self._handle_cdp_event(sess, m, p),
            )
            sess.cdp = cdp
            await cdp.connect()
            await cdp.enable_debugging()

            # Register user breakpoints inside Node Inspector before letting script run
            for (bp_path, bp_line) in list(sess.breakpoints.keys()):
                await self._apply_breakpoint_cdp(sess, bp_path, bp_line)

            sess.status = "running"
            await self._broadcast(
                project_id,
                "debug-started",
                self.serialize_session_state(project_id, sess, include_private=False),
            )
            await self._broadcast_session_status(sess, project_id)
            await cdp.run_if_waiting()
            sess.wait_task = asyncio.create_task(self._watch_process_exit(sess))
            return sess
        except Exception as exc:
            logger.exception("Failed to start CDP debug session in project %s", project_id)
            sess.status = "error"
            sess.error = str(exc)
            await self._send_error(project_id, f"Failed to start debug session: {exc}")
            await self._broadcast(
                project_id,
                "debug-session-status",
                self.serialize_session_state(project_id, sess),
            )
            await self._cleanup_session_resources(sess)
            self.sessions.pop(project_id, None)
            return None

    async def _stream_process_pipe(
        self,
        sess: CollaborativeDebugSession,
        stream: Optional[asyncio.StreamReader],
        stream_name: str,
    ) -> None:
        if stream is None:
            return
        try:
            while True:
                line_b = await stream.readline()
                if not line_b:
                    break
                text = line_b.decode("utf-8", errors="replace").rstrip("\r\n")
                if not text:
                    continue
                if text.startswith("Debugger listening on ") or text.startswith("For help, see: https://nodejs.org"):
                    await self._emit_console(sess.project_id, "debugger", text)
                else:
                    await self._emit_console(sess.project_id, stream_name, text)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def _watch_process_exit(self, sess: CollaborativeDebugSession) -> None:
        if not sess.proc:
            return
        try:
            rc = await sess.proc.wait()
            if sess.stdout_task:
                await asyncio.gather(sess.stdout_task, return_exceptions=True)
            if sess.stderr_task:
                await asyncio.gather(sess.stderr_task, return_exceptions=True)
            if not sess.stop_requested and sess.project_id in self.sessions:
                sess.status = "stopped" if rc == 0 else "error"
                sess.current_line = None
                sess.current_file = None
                sess.call_stack = []
                sess.variables = []
                if rc not in (0, None):
                    sess.error = f"Process exited with code {rc}"
                await self._emit_console(
                    sess.project_id,
                    "debugger",
                    f"Debugged process exited with code {rc}.",
                )
                await self._broadcast(
                    sess.project_id,
                    "debug-stopped",
                    {
                        "session_id": sess.session_id,
                        "reason": "process_exited",
                        "exit_code": rc,
                    },
                )
                await self._broadcast_session_status(sess, sess.project_id)
        finally:
            await self._cleanup_session_resources(sess)
            if self.sessions.get(sess.project_id) is sess:
                self.sessions.pop(sess.project_id, None)

    async def _apply_breakpoint_cdp(
        self,
        sess: CollaborativeDebugSession,
        rel_path: str,
        line: int,
    ) -> None:
        if not sess.cdp:
            return
        try:
            res = await sess.cdp.set_breakpoint_by_url(build_cdp_url_regex(rel_path), line)
            bp_id = res.get("breakpointId")
            locs = res.get("locations") or []
            actual_line = line
            if locs and isinstance(locs[0].get("lineNumber"), int):
                actual_line = int(locs[0]["lineNumber"]) + 1
            sess.breakpoints[(rel_path, line)] = {
                "verified": True,
                "breakpoint_id": bp_id,
                "resolved_line": actual_line,
            }
        except Exception as exc:
            sess.breakpoints[(rel_path, line)] = {
                "verified": False,
                "breakpoint_id": None,
            }
            await self._emit_console(
                sess.project_id,
                "debugger",
                f"Could not bind breakpoint at {rel_path}:{line}: {exc}",
            )

    async def _handle_cdp_event(
        self,
        sess: CollaborativeDebugSession,
        method: str,
        params: Dict[str, Any],
    ) -> None:
        if method == "Debugger.scriptParsed":
            sid = str(params.get("scriptId") or "")
            url = str(params.get("url") or "")
            rel = normalize_container_url_to_rel_path(url)
            if sid and rel:
                sess.script_paths[sid] = rel
            return

        if method == "Runtime.consoleAPICalled":
            ctype = str(params.get("type") or "log")
            args = params.get("args") or []
            parts = []
            for a in args:
                if "value" in a:
                    parts.append(str(a["value"]))
                elif "description" in a:
                    parts.append(str(a["description"]))
                else:
                    parts.append(str(a.get("type", "")))
            text = " ".join(parts)
            if text:
                stream = "stderr" if ctype in ("error", "assert") else "stdout"
                await self._emit_console(sess.project_id, stream, text)
            return

        if method == "Runtime.exceptionThrown":
            details = params.get("exceptionDetails") or {}
            exc_obj = details.get("exception") or {}
            msg = exc_obj.get("description") or details.get("text") or "Uncaught runtime exception"
            await self._emit_console(sess.project_id, "error", str(msg))
            return

        if method == "Debugger.resumed":
            sess.status = "running"
            sess.current_line = None
            await self._broadcast(
                sess.project_id,
                "debug-resumed",
                {"session_id": sess.session_id},
            )
            await self._broadcast_session_status(sess, sess.project_id)
            return

        if method == "Debugger.paused":
            reason = str(params.get("reason") or "")
            raw_frames = params.get("callFrames") or []

            # Skip initial Node --inspect-brk pause when user has explicit breakpoints
            if sess.awaiting_initial_brk:
                sess.awaiting_initial_brk = False
                if sess.breakpoints and reason in ("Break", "other", "debugCommand", ""):
                    if sess.cdp:
                        await sess.cdp.resume()
                    return

            sess.raw_call_frames = raw_frames
            frames_out: List[Dict[str, Any]] = []
            for idx, cf in enumerate(raw_frames):
                loc = cf.get("location") or {}
                sid = str(loc.get("scriptId") or "")
                url = str(cf.get("url") or "")
                rel_path = (
                    sess.script_paths.get(sid)
                    or normalize_container_url_to_rel_path(url)
                    or sess.entry_file
                )
                line_1 = int(loc.get("lineNumber") or 0) + 1
                col_1 = int(loc.get("columnNumber") or 0) + 1
                fn_name = str(cf.get("functionName") or "").strip() or "(anonymous)"
                frames_out.append(
                    {
                        "frame_id": str(cf.get("callFrameId") or idx),
                        "function_name": fn_name,
                        "file_path": rel_path,
                        "line": line_1,
                        "column": col_1,
                    }
                )

            sess.status = "paused"
            sess.call_stack = frames_out
            if frames_out:
                sess.selected_frame_id = frames_out[0]["frame_id"]
                sess.current_file = frames_out[0]["file_path"]
                sess.current_line = frames_out[0]["line"]
                sess.variables = (
                    await sess.cdp.extract_frame_variables(raw_frames[0])
                    if sess.cdp
                    else []
                )
            else:
                sess.selected_frame_id = None
                sess.variables = []

            await self._emit_console(
                sess.project_id,
                "debugger",
                f"Paused ({reason or 'breakpoint'}) at {sess.current_file}:{sess.current_line}",
            )
            await self._broadcast(
                sess.project_id,
                "debug-paused",
                {
                    "session_id": sess.session_id,
                    "reason": reason,
                    "current_file": sess.current_file,
                    "current_line": sess.current_line,
                },
            )
            await self._broadcast(
                sess.project_id,
                "call-stack-updated",
                {
                    "session_id": sess.session_id,
                    "selected_frame_id": sess.selected_frame_id,
                    "call_stack": sess.call_stack,
                },
            )
            await self._broadcast(
                sess.project_id,
                "variables-updated",
                {
                    "session_id": sess.session_id,
                    "frame_id": sess.selected_frame_id,
                    "variables": sess.variables,
                },
            )
            await self._broadcast_session_status(sess, sess.project_id)
            return

        if method == "Inspector.disconnected" and not sess.stop_requested:
            await self._emit_console(
                sess.project_id,
                "debugger",
                "Node.js Inspector connection closed.",
            )

    def _verify_owner(
        self,
        sess: Optional[CollaborativeDebugSession],
        actor_user_id: str,
    ) -> Tuple[bool, Optional[str]]:
        if not sess:
            return False, "No active debug session in this project."
        if sess.owner_user_id != actor_user_id:
            return (
                False,
                f"Permission denied: only {sess.owner_name} (session owner) can control this debug session.",
            )
        return True, None

    async def handle_control(
        self,
        project_id: str,
        actor_user_id: str,
        command: str,
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        ok, err = self._verify_owner(sess, actor_user_id)
        if not ok or not sess:
            await self._send_error(project_id, err or "Unauthorized debug command.", requester_ws)
            return

        if command == "stop-debug":
            await self.stop_session(project_id, actor_user_id, requester_ws=requester_ws)
            return

        if not sess.cdp:
            await self._send_error(project_id, "Debugger CDP client is not connected.", requester_ws)
            return

        try:
            if command == "continue":
                if sess.status != "paused":
                    await self._send_error(project_id, "Session is not paused.", requester_ws)
                    return
                await sess.cdp.resume()
            elif command == "pause":
                if sess.status != "running":
                    await self._send_error(project_id, "Session is not running.", requester_ws)
                    return
                await sess.cdp.pause()
            elif command == "step-over":
                if sess.status != "paused":
                    await self._send_error(project_id, "Pause at a breakpoint before stepping.", requester_ws)
                    return
                await sess.cdp.step_over()
            elif command == "step-into":
                if sess.status != "paused":
                    await self._send_error(project_id, "Pause at a breakpoint before stepping.", requester_ws)
                    return
                await sess.cdp.step_into()
            elif command == "step-out":
                if sess.status != "paused":
                    await self._send_error(project_id, "Pause at a breakpoint before stepping.", requester_ws)
                    return
                await sess.cdp.step_out()
        except Exception as exc:
            await self._send_error(project_id, f"Debug command '{command}' failed: {exc}", requester_ws)

    async def set_breakpoint(
        self,
        project_id: str,
        actor_user_id: str,
        file_path: str,
        line: int,
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        ok, err = self._verify_owner(sess, actor_user_id)
        if not ok or not sess:
            await self._send_error(project_id, err or "Unauthorized breakpoint operation.", requester_ws)
            return

        clean_path = validate_safe_relative_path(file_path)
        await self._apply_breakpoint_cdp(sess, clean_path, line)
        await self._broadcast(
            project_id,
            "breakpoint-updated",
            {
                "session_id": sess.session_id,
                "breakpoints": self.serialize_session_state(project_id, sess)["breakpoints"],
            },
        )

    async def remove_breakpoint(
        self,
        project_id: str,
        actor_user_id: str,
        file_path: str,
        line: int,
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        ok, err = self._verify_owner(sess, actor_user_id)
        if not ok or not sess:
            await self._send_error(project_id, err or "Unauthorized breakpoint operation.", requester_ws)
            return

        clean_path = validate_safe_relative_path(file_path)
        meta = sess.breakpoints.pop((clean_path, line), None)
        if meta and meta.get("breakpoint_id") and sess.cdp:
            try:
                await sess.cdp.remove_breakpoint(str(meta["breakpoint_id"]))
            except Exception:
                pass
        await self._broadcast(
            project_id,
            "breakpoint-updated",
            {
                "session_id": sess.session_id,
                "breakpoints": self.serialize_session_state(project_id, sess)["breakpoints"],
            },
        )

    async def select_stack_frame(
        self,
        project_id: str,
        actor_user_id: str,
        frame_id: Optional[str] = None,
        frame_index: Optional[int] = None,
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        ok, err = self._verify_owner(sess, actor_user_id)
        if not ok or not sess:
            await self._send_error(project_id, err or "Unauthorized stack frame selection.", requester_ws)
            return
        if sess.status != "paused" or not sess.raw_call_frames or not sess.cdp:
            await self._send_error(project_id, "Stack frames can only be inspected while paused.", requester_ws)
            return

        target_idx = None
        if frame_index is not None and 0 <= frame_index < len(sess.raw_call_frames):
            target_idx = frame_index
        elif frame_id:
            for i, cf in enumerate(sess.call_stack):
                if cf["frame_id"] == frame_id:
                    target_idx = i
                    break

        if target_idx is None:
            await self._send_error(project_id, "Requested stack frame was not found.", requester_ws)
            return

        raw_cf = sess.raw_call_frames[target_idx]
        frame_meta = sess.call_stack[target_idx]
        sess.selected_frame_id = frame_meta["frame_id"]
        sess.current_file = frame_meta["file_path"]
        sess.current_line = frame_meta["line"]
        sess.variables = await sess.cdp.extract_frame_variables(raw_cf)

        await self._broadcast(
            project_id,
            "call-stack-updated",
            {
                "session_id": sess.session_id,
                "selected_frame_id": sess.selected_frame_id,
                "call_stack": sess.call_stack,
            },
        )
        await self._broadcast(
            project_id,
            "variables-updated",
            {
                "session_id": sess.session_id,
                "frame_id": sess.selected_frame_id,
                "variables": sess.variables,
            },
        )
        await self._broadcast_session_status(sess, project_id)

    async def stop_session(
        self,
        project_id: str,
        actor_user_id: str,
        reason: str = "stopped_by_owner",
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        if not sess:
            return
        if sess.owner_user_id != actor_user_id:
            await self._send_error(
                project_id,
                f"Permission denied: only {sess.owner_name} can stop this debug session.",
                requester_ws,
            )
            return

        sess.stop_requested = True
        sess.status = "stopped"
        sess.current_line = None
        sess.current_file = None
        sess.call_stack = []
        sess.variables = []

        if sess.wait_task and not sess.wait_task.done():
            sess.wait_task.cancel()
        await self._cleanup_session_resources(sess)
        self.sessions.pop(project_id, None)

        await self._emit_console(
            project_id,
            "debugger",
            f"Debug session terminated ({reason}).",
        )
        await self._broadcast(
            project_id,
            "debug-stopped",
            {"session_id": sess.session_id, "reason": reason},
        )
        await self._broadcast_session_status(None, project_id)

    async def handle_owner_disconnect(self, project_id: str, user_id: str) -> None:
        """If the owning debugger disconnects with no remaining owner sockets, stop and clean up."""
        sess = self.sessions.get(project_id)
        if sess and sess.owner_user_id == user_id:
            await self.stop_session(project_id, user_id, reason="owner_disconnected")

    async def on_source_document_updated(
        self,
        project_id: str,
        new_content: str,
        editor_user_id: str,
        editor_name: str,
        file_id: Optional[str] = None,
        file_path: Optional[str] = None,
    ) -> None:
        """
        Queue a ~500ms debounced SHA-256 comparison whenever a source file changes in Yjs or via save.
        Detects edits by both collaborators and the debugging owner while collapsing rapid keystrokes.
        """
        sess = self.sessions.get(project_id)
        if not sess or sess.status not in ("starting", "running", "paused"):
            return

        rel_path: Optional[str] = None
        if file_id and str(file_id) in sess.file_id_to_path:
            rel_path = sess.file_id_to_path[str(file_id)]
        elif file_path:
            try:
                rel_path = validate_safe_relative_path(file_path)
            except HTTPException:
                rel_path = None
        if not rel_path or rel_path not in sess.source_versions:
            return

        existing_task = sess.debounce_tasks.get(rel_path)
        if existing_task and not existing_task.done():
            existing_task.cancel()

        sess.debounce_tasks[rel_path] = asyncio.create_task(
            self._debounced_source_check(
                sess=sess,
                file_id=str(file_id) if file_id else sess.source_versions[rel_path].get("file_id"),
                rel_path=rel_path,
                new_content=new_content,
                editor_user_id=str(editor_user_id),
                editor_name=editor_name,
            )
        )

    async def _debounced_source_check(
        self,
        sess: CollaborativeDebugSession,
        file_id: Optional[str],
        rel_path: str,
        new_content: str,
        editor_user_id: str,
        editor_name: str,
    ) -> None:
        try:
            await asyncio.sleep(sess.debounce_seconds)
            await self._evaluate_source_change(
                sess=sess,
                file_id=file_id,
                rel_path=rel_path,
                new_content=new_content,
                editor_user_id=editor_user_id,
                editor_name=editor_name,
            )
        except asyncio.CancelledError:
            return

    async def _evaluate_source_change(
        self,
        sess: CollaborativeDebugSession,
        file_id: Optional[str],
        rel_path: str,
        new_content: str,
        editor_user_id: str,
        editor_name: str,
    ) -> None:
        if self.sessions.get(sess.project_id) is not sess or sess.status not in (
            "starting",
            "running",
            "paused",
        ):
            return
        ver = sess.source_versions.get(rel_path)
        if not ver:
            return

        new_hash = compute_sha256(new_content)
        if new_hash == ver["current_hash"]:
            return

        ver["current_hash"] = new_hash
        now_iso = datetime.now(timezone.utc).isoformat()

        # File reverted back to its original captured snapshot hash
        if new_hash == ver["original_hash"]:
            ver["last_notified_hash"] = new_hash
            sess.changed_files.pop(rel_path, None)
            if not sess.changed_files and sess.is_stale:
                sess.is_stale = False
                sess.stale_since = None
                sess.notification_dismissed = False
                await self._send_to_owner(
                    sess,
                    "debug-session-fresh",
                    {
                        "session_id": sess.session_id,
                        "file_id": file_id or ver.get("file_id"),
                        "file_path": rel_path,
                        "is_stale": False,
                        "timestamp": now_iso,
                    },
                )
                await self._emit_console(
                    sess.project_id,
                    "debugger",
                    f"Source file {rel_path} reverted to debugged version; session is fresh.",
                )
                await self._broadcast_session_status(sess, sess.project_id)
            return

        # New divergent state -> mark stale and notify ONLY the debugging session owner
        if new_hash == ver["last_notified_hash"]:
            return

        ver["last_notified_hash"] = new_hash
        line_range = compute_line_change_range(ver["original_content"], new_content)
        sess.is_stale = True
        if not sess.stale_since:
            sess.stale_since = now_iso
        sess.notification_dismissed = False

        change_record = {
            "file_id": file_id or ver.get("file_id"),
            "file_path": rel_path,
            "original_hash": ver["original_hash"],
            "current_hash": new_hash,
            "modified_by": editor_name,
            "modified_by_user_id": editor_user_id,
            "modified_at": now_iso,
            "changed_line_range": line_range,
        }
        sess.changed_files[rel_path] = change_record

        await self._send_to_owner(
            sess,
            "code-changed",
            {
                "session_id": sess.session_id,
                "file_id": change_record["file_id"],
                "file_path": rel_path,
                "file_name": rel_path.rsplit("/", 1)[-1],
                "modified_by": editor_name,
                "modified_by_user_id": editor_user_id,
                "timestamp": now_iso,
                "changed_line_range": line_range,
                "original_hash": ver["original_hash"],
                "current_hash": new_hash,
                "is_stale": True,
                "message": "Code changed since this debug session started. Execution state may belong to an older version.",
            },
        )
        await self._send_to_owner(
            sess,
            "debug-session-stale",
            {
                "session_id": sess.session_id,
                "is_stale": True,
                "stale_since": sess.stale_since,
                "changed_files": list(sess.changed_files.values()),
            },
        )
        await self._emit_console(
            sess.project_id,
            "debugger",
            f"Source modified in {rel_path} by {editor_name}; debug session marked stale.",
        )
        await self._broadcast_session_status(sess, sess.project_id)

    async def dismiss_notification(
        self,
        project_id: str,
        actor_user_id: str,
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        ok, err = self._verify_owner(sess, actor_user_id)
        if not ok or not sess:
            await self._send_error(project_id, err or "No active debug session.", requester_ws)
            return
        sess.notification_dismissed = True
        await self._send_to_owner(
            sess,
            "debug-session-status",
            self.serialize_session_state(project_id, sess, include_private=True),
        )

    async def refresh_source_view(
        self,
        project_id: str,
        actor_user_id: str,
        latest_files: List[Dict[str, Any]],
        requester_ws: Any = None,
    ) -> None:
        sess = self.sessions.get(project_id)
        payload = {
            "type": "source-view-refreshed",
            "project_id": project_id,
            "session_id": sess.session_id if sess else None,
            "is_stale": bool(sess.is_stale) if sess else False,
            "files": latest_files,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if requester_ws is not None:
            try:
                await requester_ws.send_json(payload)
                return
            except Exception:
                pass
        await collab_manager.send_to_project_user(project_id, actor_user_id, payload)

    async def restart_session(
        self,
        project_id: str,
        actor_user_id: str,
        actor_name: str,
        files: list[tuple[str, str]],
        file_records: Optional[list[tuple[str, str, str]]] = None,
        entry_file: Optional[str] = None,
        breakpoints: Optional[list[tuple[str, int]]] = None,
        requester_ws: Any = None,
        debounce_seconds: Optional[float] = None,
    ) -> Optional[CollaborativeDebugSession]:
        sess = self.sessions.get(project_id)
        if sess:
            ok, err = self._verify_owner(sess, actor_user_id)
            if not ok:
                await self._send_error(
                    project_id,
                    err or "Permission denied: only the session owner can restart debugging.",
                    requester_ws,
                )
                return None
            target_entry = entry_file or sess.entry_file
            bp_list = (
                breakpoints
                if breakpoints is not None and len(breakpoints) > 0
                else [(fp, ln) for (fp, ln) in sess.breakpoints.keys()]
            )
            eff_debounce = debounce_seconds if debounce_seconds is not None else sess.debounce_seconds
            # Preflight validate bundle and Docker availability before stopping existing stale session
            try:
                clean_target = validate_safe_relative_path(target_entry)
                if not clean_target.lower().endswith(ALLOWED_JS_EXTENSIONS):
                    await self._send_error(
                        project_id,
                        "CDP debugging currently supports JavaScript files (.js, .mjs, .cjs).",
                        requester_ws,
                    )
                    return None
                validate_project_bundle(files, clean_target)
            except HTTPException as exc:
                await self._send_error(project_id, str(exc.detail), requester_ws)
                return None
            docker_ok, docker_msg = is_docker_available()
            if not docker_ok:
                await self._send_error(
                    project_id,
                    f"Docker debug sandbox unavailable: {docker_msg}",
                    requester_ws,
                )
                return None
            await self.stop_session(
                project_id,
                actor_user_id,
                reason="restarting",
                requester_ws=requester_ws,
            )
        else:
            if not entry_file:
                await self._send_error(
                    project_id,
                    "No entry file available to restart debugging.",
                    requester_ws,
                )
                return None
            target_entry = entry_file
            bp_list = breakpoints or []
            eff_debounce = debounce_seconds if debounce_seconds is not None else 0.5

        new_sess = await self.start_session(
            project_id=project_id,
            owner_user_id=actor_user_id,
            owner_name=actor_name,
            files=files,
            entry_file=target_entry,
            initial_breakpoints=bp_list,
            requester_ws=requester_ws,
            file_records=file_records,
            debounce_seconds=eff_debounce,
        )
        if new_sess:
            await collab_manager.broadcast_project_event(
                project_id,
                {
                    "type": "debug-session-restarted",
                    "project_id": project_id,
                    **self.serialize_session_state(project_id, new_sess, include_private=False),
                },
                exclude_user_id=new_sess.owner_user_id,
            )
            await self._send_to_owner(
                new_sess,
                "debug-session-restarted",
                self.serialize_session_state(project_id, new_sess, include_private=True),
            )
            await self._emit_console(
                project_id,
                "debugger",
                f"Debug session restarted on latest source ({new_sess.entry_file}).",
            )
        return new_sess

    async def _cleanup_session_resources(self, sess: CollaborativeDebugSession) -> None:
        for task in list(sess.debounce_tasks.values()):
            if not task.done():
                task.cancel()
        sess.debounce_tasks.clear()
        if sess.cdp:
            await sess.cdp.close()
            sess.cdp = None
        if sess.stdout_task and not sess.stdout_task.done():
            sess.stdout_task.cancel()
        if sess.stderr_task and not sess.stderr_task.done():
            sess.stderr_task.cancel()
        await force_remove_container(sess.container_name)
        if sess.proc and sess.proc.returncode is None:
            try:
                sess.proc.kill()
            except Exception:
                pass
        remove_temp_workdir(sess.workdir)


docker_debug_manager = DockerDebugManager()
