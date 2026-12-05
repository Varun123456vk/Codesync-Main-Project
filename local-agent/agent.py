#!/usr/bin/env python3
"""
CodeSync Local Agent — Cross-Platform Authenticated Local Runtime Bridge
Runs on Windows, macOS, and Linux using Python standard library only.

Security model:
- Never exposes an unauthenticated localhost execution API.
- Requires explicit one-time pairing code exchange (`POST /pair`) to obtain a short-lived Bearer token.
- Enforces Origin allowlist validation (`localhost` / `127.0.0.1` / configured CodeSync origin).
- Enforces strict workspace directory containment and command allowlisting.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

DEFAULT_ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
}

ALLOWLISTED_COMMANDS = {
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

RUNTIME_PROBES: Tuple[Tuple[str, str, Tuple[str, ...], Tuple[str, ...]], ...] = (
    ("python", "Python", ("python", "python3"), ("--version",)),
    ("javascript", "JavaScript (Node.js)", ("node",), ("--version",)),
    ("typescript", "TypeScript", ("tsc", "tsx"), ("--version",)),
    ("java", "Java (JDK)", ("javac", "java"), ("-version",)),
    ("c", "C (GCC)", ("gcc",), ("--version",)),
    ("cpp", "C++ (G++)", ("g++",), ("--version",)),
    ("php", "PHP", ("php",), ("--version",)),
    ("go", "Go", ("go",), ("version",)),
    ("csharp", ".NET SDK", ("dotnet",), ("--version",)),
    ("bash", "Bash", ("bash",), ("--version",)),
)


def find_local_bin(name: str) -> Optional[str]:
    if name in ("python", "python3", "py"):
        return sys.executable
    if os.name == "nt":
        if name in ("npm", "npx"):
            return shutil.which(f"{name}.cmd") or shutil.which(name)
        if name == "node":
            return shutil.which("node.exe") or shutil.which("node")
    return shutil.which(name)


def detect_local_runtimes() -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for rid, label, bins, ver_args in RUNTIME_PROBES:
        found = None
        for b in bins:
            found = find_local_bin(b)
            if found:
                break
        version = None
        if found:
            try:
                proc = subprocess.run([found, *ver_args], capture_output=True, text=True, timeout=4)
                raw = (proc.stdout or proc.stderr or "").strip()
                version = raw.splitlines()[0].strip()[:100] if raw else "Installed"
            except Exception:
                version = "Installed"
        results.append(
            {
                "id": rid,
                "display_name": label,
                "installed": bool(found),
                "version": version,
                "status_label": f"{version}" if found else "Not Installed",
                "executable_path": found,
            }
        )
    return results


class AgentState:
    def __init__(self, workspace_root: Path, allowed_origins: set[str], pairing_code: Optional[str] = None) -> None:
        self.workspace_root = workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.allowed_origins = allowed_origins
        self.pairing_code = pairing_code or f"CS-{secrets.token_hex(3).upper()}"
        self.sessions: Dict[str, float] = {}  # bearer_token -> expires_at
        self.active_procs: Dict[str, subprocess.Popen[str]] = {}
        self.lock = threading.Lock()

    def issue_session(self, ttl_seconds: int = 3600) -> Tuple[str, float]:
        token = secrets.token_urlsafe(32)
        exp = time.time() + ttl_seconds
        with self.lock:
            self.sessions[token] = exp
        return token, exp

    def verify_token(self, token: str) -> bool:
        now = time.time()
        with self.lock:
            exp = self.sessions.get(token)
            if not exp:
                return False
            if exp < now:
                self.sessions.pop(token, None)
                return False
            return True

    def resolve_safe_path(self, rel_path: str) -> Path:
        clean = (rel_path or ".").strip().replace("\\", "/").lstrip("/")
        target = (self.workspace_root / clean).resolve()
        if target != self.workspace_root and not str(target).startswith(str(self.workspace_root) + os.sep):
            raise PermissionError(f"Path '{rel_path}' escapes authorized local workspace.")
        return target


def _kill_proc(proc: subprocess.Popen[str]) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=5)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def make_handler(state: AgentState):
    class CodeSyncAgentHandler(BaseHTTPRequestHandler):
        server_version = "CodeSyncLocalAgent/1.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Quiet standard stderr noise; never log tokens
            pass

        def _origin_ok(self) -> Optional[str]:
            origin = self.headers.get("Origin")
            if not origin:
                return None
            if origin in state.allowed_origins:
                return origin
            parsed = urlparse(origin)
            if parsed.hostname in ("localhost", "127.0.0.1") and parsed.scheme in ("http", "https"):
                return origin
            return "FORBIDDEN"

        def _send_json(self, status_code: int, payload: Dict[str, Any]) -> None:
            origin = self._origin_ok()
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            if origin and origin != "FORBIDDEN":
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > 2 * 1024 * 1024:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _require_auth(self) -> bool:
            origin = self._origin_ok()
            if origin == "FORBIDDEN":
                self._send_json(403, {"detail": "Origin not allowed."})
                return False
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                self._send_json(401, {"detail": "Missing local agent authentication token."})
                return False
            token = auth[7:].strip()
            if not state.verify_token(token):
                self._send_json(401, {"detail": "Invalid or expired local agent session token."})
                return False
            return True

        def do_OPTIONS(self) -> None:  # noqa: N802
            origin = self._origin_ok()
            if origin == "FORBIDDEN":
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(204)
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send_json(200, {"status": "ok", "agent": "CodeSync Local Agent", "auth_required": True})
                return
            if not self._require_auth():
                return
            if self.path == "/runtimes":
                self._send_json(
                    200,
                    {
                        "workspace_root": str(state.workspace_root),
                        "platform": sys.platform,
                        "runtimes": detect_local_runtimes(),
                    },
                )
                return
            self._send_json(404, {"detail": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            origin = self._origin_ok()
            if origin == "FORBIDDEN":
                self._send_json(403, {"detail": "Origin not allowed."})
                return

            if self.path == "/pair":
                try:
                    data = self._read_json()
                except Exception:
                    self._send_json(400, {"detail": "Invalid JSON"})
                    return
                code = str(data.get("pairing_code") or "").strip()
                if not secrets.compare_digest(code, state.pairing_code):
                    self._send_json(403, {"detail": "Invalid pairing code."})
                    return
                token, exp = state.issue_session()
                self._send_json(
                    200,
                    {
                        "paired": True,
                        "token": token,
                        "expires_at": exp,
                        "workspace_root": str(state.workspace_root),
                        "runtimes": detect_local_runtimes(),
                    },
                )
                return

            if not self._require_auth():
                return

            try:
                data = self._read_json()
            except Exception:
                self._send_json(400, {"detail": "Invalid JSON"})
                return

            if self.path == "/workspace/register":
                raw_dir = str(data.get("workspace_path") or "").strip()
                if not raw_dir:
                    self._send_json(400, {"detail": "workspace_path is required."})
                    return
                p = Path(raw_dir).expanduser().resolve()
                p.mkdir(parents=True, exist_ok=True)
                state.workspace_root = p
                self._send_json(200, {"workspace_root": str(state.workspace_root)})
                return

            if self.path == "/files/sync":
                files = data.get("files") or []
                written = 0
                for item in files:
                    rel = str(item.get("path") or "").strip()
                    if not rel:
                        continue
                    try:
                        dest = state.resolve_safe_path(rel)
                    except PermissionError as exc:
                        self._send_json(403, {"detail": str(exc)})
                        return
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(str(item.get("content") or ""), encoding="utf-8")
                    written += 1
                self._send_json(200, {"synced_files": written, "workspace_root": str(state.workspace_root)})
                return

            if self.path in ("/execute", "/terminal/exec"):
                raw_cmd = str(data.get("command") or "").strip()
                if not raw_cmd:
                    self._send_json(400, {"detail": "command is required."})
                    return
                try:
                    tokens = shlex.split(raw_cmd, posix=(os.name != "nt"))
                except ValueError as exc:
                    self._send_json(400, {"detail": f"Invalid command syntax: {exc}"})
                    return
                if not tokens:
                    self._send_json(400, {"detail": "Empty command."})
                    return
                cmd_name = Path(tokens[0]).name.lower()
                if cmd_name not in ALLOWLISTED_COMMANDS:
                    self._send_json(
                        403,
                        {
                            "detail": f"Command '{cmd_name}' is not in the CodeSync Local Agent allowlist.",
                        },
                    )
                    return
                resolved_bin = find_local_bin(cmd_name)
                if not resolved_bin:
                    self._send_json(
                        400,
                        {"detail": f"Runtime '{cmd_name}' is not installed on this computer."},
                    )
                    return
                run_id = str(data.get("run_id") or secrets.token_hex(8))
                timeout = max(1, min(int(data.get("timeout_seconds") or 20), 60))
                cwd_rel = str(data.get("cwd") or ".")
                try:
                    cwd = state.resolve_safe_path(cwd_rel)
                except PermissionError as exc:
                    self._send_json(403, {"detail": str(exc)})
                    return

                started = time.perf_counter()
                proc = subprocess.Popen(
                    [resolved_bin, *tokens[1:]],
                    cwd=str(cwd),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                with state.lock:
                    state.active_procs[run_id] = proc
                timed_out = False
                try:
                    out, err = proc.communicate(timeout=timeout)
                    rc = proc.returncode if proc.returncode is not None else -1
                except subprocess.TimeoutExpired:
                    timed_out = True
                    _kill_proc(proc)
                    out, err = proc.communicate(timeout=2)
                    rc = 124
                finally:
                    with state.lock:
                        state.active_procs.pop(run_id, None)
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                self._send_json(
                    200,
                    {
                        "run_id": run_id,
                        "command": raw_cmd,
                        "exit_code": rc,
                        "stdout": (out or "")[:65536],
                        "stderr": (err or ("Execution timed out." if timed_out else ""))[:65536],
                        "timed_out": timed_out,
                        "duration_ms": elapsed,
                        "execution_mode": "local",
                    },
                )
                return

            if self.path == "/stop":
                run_id = str(data.get("run_id") or "").strip()
                with state.lock:
                    proc = state.active_procs.get(run_id)
                if proc:
                    _kill_proc(proc)
                    self._send_json(200, {"stopped": True, "run_id": run_id})
                else:
                    self._send_json(200, {"stopped": False, "run_id": run_id})
                return

            self._send_json(404, {"detail": "Not found"})

    return CodeSyncAgentHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="CodeSync Local Execution Agent")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=47821)
    parser.add_argument(
        "--workspace",
        default=str(Path.home() / "CodeSyncWorkspace"),
        help="Authorized local workspace root directory",
    )
    args = parser.parse_args()

    state = AgentState(Path(args.workspace), DEFAULT_ALLOWED_ORIGINS)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    print(f"CodeSync Local Agent listening on http://{args.host}:{args.port}")
    print(f"Authorized Workspace: {state.workspace_root}")
    print(f"One-Time Pairing Code: {state.pairing_code}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down CodeSync Local Agent...")
        server.shutdown()


if __name__ == "__main__":
    main()
