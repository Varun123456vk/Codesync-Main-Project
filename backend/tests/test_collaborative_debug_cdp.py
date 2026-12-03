"""
Phase 6 Collaborative Node.js CDP Debugging Tests:
1. Sample JS program (variables, nested objects, function call, loop, predictable result)
2. Hardened Docker debug command flags & loopback-only CDP binding
3. WebSocket debug events (start-debug, breakpoint pause, Variables + nested props,
   Call Stack + select-stack-frame, continue, pause, step-over, step-into, step-out, stop-debug)
4. Collaborative permission enforcement (2nd collaborator observes read-only, blocked from control;
   viewer blocked from starting debug)
5. Normal Run execution remains separate and unaffected
6. Optional live Docker CDP test (skipped automatically when Docker Engine is not installed)
"""
import asyncio
import importlib
import json
import os
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.debugging.docker_debug_manager import (
    build_docker_debug_command,
    docker_debug_manager,
    normalize_container_url_to_rel_path,
)
from app.execution.sandbox_manager import is_docker_available
from app.main import app


SAMPLE_JS_PROGRAM = """\
function calculateScore(items, multiplier) {
  let total = 0;
  const history = [];
  for (let i = 0; i < items.length; i++) {
    total += items[i] * multiplier;
    history.push({ index: i, runningTotal: total });
  }
  const summary = { count: items.length, meta: { label: 'batch-1', finalTotal: total } };
  return { total, history, summary };
}

const inputItems = [10, 20, 30];
const result = calculateScore(inputItems, 2);
console.log('FINAL_TOTAL=' + result.total);
"""


def _setup_jwks(monkeypatch):
    issuer = "https://debug-phase6.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://debug-phase6.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "phase6-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_jwt(private_key, issuer: str, prefix: str) -> str:
    uid = str(uuid.uuid4())
    now = int(time.time())
    return jwt.encode(
        {
            "sub": uid,
            "email": f"{prefix}_{uid[:8]}@codesync.io",
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"{prefix.title()} Dev"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "phase6-key"},
    )


def test_docker_debug_command_security_and_path_mapping():
    cmd = build_docker_debug_command(
        "codesync-dbg-1", "/tmp/codesync_dbg", "src/debug_sample.js", 49123
    )
    assert "127.0.0.1:49123:9229" in cmd
    assert "--user=10001:10001" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd
    assert "--read-only" in cmd
    assert "--memory=128m" in cmd
    assert "--cpus=0.5" in cmd
    assert "--pids-limit=64" in cmd
    assert "--inspect-brk=0.0.0.0:9229" in cmd
    assert "/var/run/docker.sock" not in " ".join(cmd)

    assert normalize_container_url_to_rel_path("file:///workspace/src/debug_sample.js") == "src/debug_sample.js"
    assert normalize_container_url_to_rel_path("/workspace/src/debug_sample.js") == "src/debug_sample.js"


class _FakePipe:
    def __init__(self, lines: list[bytes]):
        self._lines = list(lines)

    async def readline(self) -> bytes:
        await asyncio.sleep(0.01)
        if self._lines:
            return self._lines.pop(0)
        return b""


class _FakeDebugProc:
    def __init__(self):
        self.stdout = _FakePipe([b"FINAL_TOTAL=120\n"])
        self.stderr = _FakePipe([b"Debugger listening on ws://127.0.0.1:9229/id\n"])
        self.returncode = None
        self._done = False

    async def wait(self) -> int:
        while not self._done:
            await asyncio.sleep(0.05)
        self.returncode = 0
        return 0

    def kill(self) -> None:
        self._done = True
        self.returncode = -9


class _FakeCDPClient:
    """Simulated Node Inspector CDP peer for deterministic protocol verification."""

    def __init__(self, ws_url: str, on_event):
        self.ws_url = ws_url
        self.on_event = on_event
        self.commands: list[tuple[str, dict]] = []
        self.breakpoints: dict[str, tuple[str, int]] = {}
        self.bp_seq = 0
        self.closed = False

    async def connect(self) -> None:
        return None

    async def close(self) -> None:
        self.closed = True

    async def enable_debugging(self) -> None:
        self.commands.append(("enable_debugging", {}))
        await self.on_event(
            "Debugger.scriptParsed",
            {"scriptId": "s-1", "url": "file:///workspace/src/debug_sample.js"},
        )

    async def run_if_waiting(self) -> None:
        self.commands.append(("Runtime.runIfWaitingForDebugger", {}))
        # Emit initial --inspect-brk pause at line 0 (1-based line 1)
        await self.on_event(
            "Debugger.paused",
            {
                "reason": "Break",
                "callFrames": [
                    {
                        "callFrameId": "frame-init",
                        "functionName": "",
                        "url": "file:///workspace/src/debug_sample.js",
                        "location": {"scriptId": "s-1", "lineNumber": 0, "columnNumber": 0},
                        "scopeChain": [],
                    }
                ],
            },
        )

    async def set_breakpoint_by_url(self, url_regex: str, line_1based: int) -> dict:
        self.bp_seq += 1
        bp_id = f"bp-{self.bp_seq}"
        self.breakpoints[bp_id] = (url_regex, line_1based)
        self.commands.append(("Debugger.setBreakpointByUrl", {"urlRegex": url_regex, "line": line_1based}))
        return {"breakpointId": bp_id, "locations": [{"lineNumber": line_1based - 1}]}

    async def remove_breakpoint(self, breakpoint_id: str) -> None:
        self.breakpoints.pop(breakpoint_id, None)
        self.commands.append(("Debugger.removeBreakpoint", {"breakpointId": breakpoint_id}))

    def _sample_frames(self, top_line_0: int = 4):
        return [
            {
                "callFrameId": "frame-calc-0",
                "functionName": "calculateScore",
                "url": "file:///workspace/src/debug_sample.js",
                "location": {"scriptId": "s-1", "lineNumber": top_line_0, "columnNumber": 4},
                "scopeChain": [{"type": "local", "object": {"objectId": "scope-calc"}}],
            },
            {
                "callFrameId": "frame-main-1",
                "functionName": "(module)",
                "url": "file:///workspace/src/debug_sample.js",
                "location": {"scriptId": "s-1", "lineNumber": 12, "columnNumber": 15},
                "scopeChain": [{"type": "local", "object": {"objectId": "scope-main"}}],
            },
        ]

    async def extract_frame_variables(self, call_frame: dict, max_depth: int = 2) -> list[dict]:
        fid = call_frame.get("callFrameId")
        if fid == "frame-main-1":
            return [
                {
                    "name": "inputItems",
                    "value": "[10, 20, 30]",
                    "type": "array",
                    "expandable": True,
                    "children": [
                        {"name": "0", "value": "10", "type": "number", "expandable": False, "children": []},
                        {"name": "1", "value": "20", "type": "number", "expandable": False, "children": []},
                        {"name": "2", "value": "30", "type": "number", "expandable": False, "children": []},
                    ],
                }
            ]
        return [
            {"name": "total", "value": "20", "type": "number", "expandable": False, "children": []},
            {"name": "multiplier", "value": "2", "type": "number", "expandable": False, "children": []},
            {"name": "i", "value": "0", "type": "number", "expandable": False, "children": []},
            {
                "name": "summary",
                "value": "{count: 3, meta: Object}",
                "type": "object",
                "expandable": True,
                "children": [
                    {"name": "count", "value": "3", "type": "number", "expandable": False, "children": []},
                    {
                        "name": "meta",
                        "value": "{label: \"batch-1\", finalTotal: 20}",
                        "type": "object",
                        "expandable": True,
                        "children": [
                            {"name": "label", "value": "\"batch-1\"", "type": "string", "expandable": False, "children": []}
                        ],
                    },
                ],
            },
        ]

    async def resume(self) -> None:
        self.commands.append(("Debugger.resume", {}))
        await self.on_event("Debugger.resumed", {})
        await self.on_event(
            "Debugger.paused",
            {"reason": "breakpoint", "callFrames": self._sample_frames(top_line_0=4)},
        )

    async def pause(self) -> None:
        self.commands.append(("Debugger.pause", {}))
        await self.on_event(
            "Debugger.paused",
            {"reason": "pause", "callFrames": self._sample_frames(top_line_0=5)},
        )

    async def step_over(self) -> None:
        self.commands.append(("Debugger.stepOver", {}))
        await self.on_event("Debugger.resumed", {})
        await self.on_event(
            "Debugger.paused",
            {"reason": "step", "callFrames": self._sample_frames(top_line_0=5)},
        )

    async def step_into(self) -> None:
        self.commands.append(("Debugger.stepInto", {}))
        await self.on_event("Debugger.resumed", {})
        await self.on_event(
            "Debugger.paused",
            {"reason": "step", "callFrames": self._sample_frames(top_line_0=6)},
        )

    async def step_out(self) -> None:
        self.commands.append(("Debugger.stepOut", {}))
        await self.on_event("Debugger.resumed", {})
        await self.on_event(
            "Debugger.paused",
            {"reason": "step", "callFrames": self._sample_frames(top_line_0=12)},
        )


def test_collaborative_cdp_debug_workflow_and_permissions(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    owner_tok = _mint_jwt(private_key, issuer, "dbgowner")
    collab_tok = _mint_jwt(private_key, issuer, "dbgcollab")
    viewer_tok = _mint_jwt(private_key, issuer, "dbgviewer")

    owner_h = {"Authorization": f"Bearer {owner_tok}"}

    dbg_mod = importlib.import_module("app.debugging.docker_debug_manager")
    removed_containers: list[str] = []
    removed_workdirs: list[str] = []
    created_cdp_clients: list[_FakeCDPClient] = []
    fake_proc = _FakeDebugProc()

    async def _fake_discover(self, host_port: int, timeout_s: float = 6.0) -> str:
        return f"ws://127.0.0.1:{host_port}/mock-target"

    def _fake_cdp_factory(ws_url: str, on_event):
        client_inst = _FakeCDPClient(ws_url, on_event)
        created_cdp_clients.append(client_inst)
        return client_inst

    async def _fake_subproc(*args, **kwargs):
        return fake_proc

    async def _fake_rm_container(name: str):
        removed_containers.append(name)
        fake_proc._done = True

    def _fake_rm_workdir(workdir: str | None):
        if workdir:
            removed_workdirs.append(workdir)
        if workdir and os.path.exists(workdir):
            import shutil
            shutil.rmtree(workdir, ignore_errors=True)

    monkeypatch.setattr(dbg_mod, "is_docker_available", lambda: (True, "Docker 27.0"))
    monkeypatch.setattr(dbg_mod, "NodeCDPClient", _fake_cdp_factory)
    monkeypatch.setattr(dbg_mod.DockerDebugManager, "_discover_cdp_ws_url", _fake_discover)
    monkeypatch.setattr(dbg_mod.asyncio, "create_subprocess_exec", _fake_subproc)
    monkeypatch.setattr(dbg_mod, "force_remove_container", _fake_rm_container)
    monkeypatch.setattr(dbg_mod, "remove_temp_workdir", _fake_rm_workdir)

    with TestClient(app) as client:
        collab_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {collab_tok}"}).json()
        viewer_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {viewer_tok}"}).json()

        proj = client.post(
            "/api/projects",
            headers=owner_h,
            json={
                "name": f"Phase6Debug_{uuid.uuid4().hex[:6]}",
                "programming_language": "JavaScript",
                "template": "Basic Project",
                "invite_emails": [collab_me["email"], viewer_me["email"]],
            },
        ).json()
        pid = proj["id"]
        for tok in (collab_tok, viewer_tok):
            hdr = {"Authorization": f"Bearer {tok}"}
            invs = client.get("/api/invitations/me", headers=hdr).json()
            inv_id = next(i["id"] for i in invs if i["project_id"] == pid)
            assert client.post(f"/api/invitations/{inv_id}/accept", headers=hdr).status_code == 200
        client.patch(
            f"/api/projects/{pid}/members/{viewer_me['id']}",
            headers=owner_h,
            json={"role": "viewer"},
        )

        client.post(
            f"/api/projects/{pid}/files",
            headers=owner_h,
            json={"path": "src/debug_sample.js", "content": SAMPLE_JS_PROGRAM},
        )

        with client.websocket_connect(f"/ws/projects/{pid}?token={owner_tok}") as ws_owner:
            with client.websocket_connect(f"/ws/projects/{pid}?token={collab_tok}") as ws_collab:
                with client.websocket_connect(f"/ws/projects/{pid}?token={viewer_tok}") as ws_viewer:
                    # Viewer cannot start debug
                    ws_viewer.send_json({"type": "start-debug", "entry_file": "src/debug_sample.js", "breakpoints": []})
                    # Drain until debug-error arrives on viewer socket
                    got_viewer_err = False
                    for _ in range(8):
                        m = ws_viewer.receive_json()
                        if m.get("type") == "debug-error":
                            got_viewer_err = True
                            break
                    assert got_viewer_err

                    # Owner starts collaborative debugging with breakpoint on line 5 inside loop
                    ws_owner.send_json(
                        {
                            "type": "start-debug",
                            "entry_file": "src/debug_sample.js",
                            "breakpoints": [{"file_path": "src/debug_sample.js", "line": 5}],
                        }
                    )

                    owner_events = []
                    for _ in range(20):
                        ev = ws_owner.receive_json()
                        owner_events.append(ev)
                        if ev.get("type") == "debug-session-status" and ev.get("status") == "paused":
                            break

                    types = {e.get("type") for e in owner_events}
                    assert "debug-started" in types
                    assert "debug-paused" in types
                    assert "variables-updated" in types
                    assert "call-stack-updated" in types

                    var_ev = next(e for e in reversed(owner_events) if e.get("type") == "variables-updated")
                    var_names = {v["name"] for v in var_ev["variables"]}
                    assert {"total", "multiplier", "i", "summary"}.issubset(var_names)
                    summary_node = next(v for v in var_ev["variables"] if v["name"] == "summary")
                    assert summary_node["expandable"] is True
                    assert len(summary_node["children"]) >= 2

                    cs_ev = next(e for e in reversed(owner_events) if e.get("type") == "call-stack-updated")
                    assert cs_ev["call_stack"][0]["function_name"] == "calculateScore"
                    assert cs_ev["call_stack"][0]["line"] == 5

                    # Second collaborator observes debug-started/debug-paused, but CANNOT control session
                    collab_events = []
                    for _ in range(20):
                        ev = ws_collab.receive_json()
                        collab_events.append(ev)
                        if ev.get("type") == "debug-session-status" and ev.get("status") == "paused":
                            break
                    assert any(e.get("type") == "debug-paused" for e in collab_events)

                    ws_collab.send_json({"type": "step-over"})
                    err_ev = None
                    for _ in range(5):
                        ev = ws_collab.receive_json()
                        if ev.get("type") == "debug-error":
                            err_ev = ev
                            break
                    assert err_ev is not None and "Permission denied" in err_ev["message"]

                    # Owner selects caller frame -> variables update cleanly
                    ws_owner.send_json({"type": "select-stack-frame", "frame_index": 1})
                    caller_vars = None
                    for _ in range(8):
                        ev = ws_owner.receive_json()
                        if ev.get("type") == "variables-updated":
                            caller_vars = ev
                            break
                    assert caller_vars is not None
                    assert caller_vars["variables"][0]["name"] == "inputItems"

                    # Owner executes step-over, step-into, step-out, continue, and stop-debug
                    for cmd in ("step-over", "step-into", "step-out", "continue"):
                        ws_owner.send_json({"type": cmd})
                        seen_resumed = False
                        seen_paused = False
                        for _ in range(10):
                            ev = ws_owner.receive_json()
                            if ev.get("type") == "debug-resumed":
                                seen_resumed = True
                            if ev.get("type") == "debug-paused":
                                seen_paused = True
                            if seen_resumed and seen_paused:
                                break
                        assert seen_resumed and seen_paused

                    ws_owner.send_json({"type": "set-breakpoint", "file_path": "src/debug_sample.js", "line": 8})
                    ws_owner.send_json({"type": "remove-breakpoint", "file_path": "src/debug_sample.js", "line": 8})
                    ws_owner.send_json({"type": "stop-debug"})

                    stopped_seen = False
                    for _ in range(12):
                        ev = ws_owner.receive_json()
                        if ev.get("type") == "debug-stopped":
                            stopped_seen = True
                            break
                    assert stopped_seen

        assert len(removed_containers) >= 1
        assert len(removed_workdirs) >= 1 and not os.path.exists(removed_workdirs[-1])
        assert docker_debug_manager.get_session(pid) is None

        # Verify normal Run endpoint remains separate and functional
        runner_mod = importlib.import_module("app.execution.container_runner")
        monkeypatch.setattr(runner_mod, "is_docker_available", lambda: (True, "Docker 27.0"))
        run_res = client.post(
            f"/api/projects/{pid}/runs",
            headers=owner_h,
            json={"entry_file": "src/debug_sample.js", "language": "nodejs", "timeout_seconds": 5},
        )
        assert run_res.status_code == 201

        client.delete(f"/api/projects/{pid}", headers=owner_h)


@pytest.mark.skipif(not is_docker_available()[0], reason="Docker daemon is not available on host")
def test_live_docker_cdp_debug_session(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    tok = _mint_jwt(private_key, issuer, "livedbg")
    h = {"Authorization": f"Bearer {tok}"}

    with TestClient(app) as client:
        proj = client.post(
            "/api/projects",
            headers=h,
            json={"name": f"LiveCDP_{uuid.uuid4().hex[:6]}", "programming_language": "JavaScript"},
        ).json()
        pid = proj["id"]
        client.post(
            f"/api/projects/{pid}/files",
            headers=h,
            json={"path": "src/debug_sample.js", "content": SAMPLE_JS_PROGRAM},
        )
        with client.websocket_connect(f"/ws/projects/{pid}?token={tok}") as ws:
            ws.send_json(
                {
                    "type": "start-debug",
                    "entry_file": "src/debug_sample.js",
                    "breakpoints": [{"file_path": "src/debug_sample.js", "line": 5}],
                }
            )
            paused = False
            for _ in range(25):
                ev = ws.receive_json()
                if ev.get("type") == "debug-paused":
                    paused = True
                    break
            assert paused
            ws.send_json({"type": "stop-debug"})
        client.delete(f"/api/projects/{pid}", headers=h)
