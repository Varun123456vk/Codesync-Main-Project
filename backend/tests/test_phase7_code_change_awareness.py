"""
Phase 7: Code-Change Awareness During Debugging — Automated Tests

Verifies all 9 required scenarios:
1. Developer A starts debugging; Developer B edits a source file via Yjs -> Developer A receives `code-changed`.
2. Developer A edits a source file during debugging -> stale state is detected.
3. Multiple rapid sequential edits within the ~500 ms debounce window produce a single debounced notification.
4. Reverting a file back to its original content clears stale state (`debug-session-fresh`).
5. Restart Debugging captures latest code, starts a new session, clears stale state (`debug-session-restarted`).
6. Dismissing the banner (`dismiss-code-change-notification`) does not restart debugging.
7. Refresh View (`refresh-source-view`) returns synced source without restarting debugging or clearing stale status.
8. Unrelated users (and non-owner project collaborators) do not receive private `code-changed` notifications.
9. Unauthorized users cannot restart another user's debug session.
"""
import asyncio
import importlib
import json
import time
import uuid

import jwt
import pycrdt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.debugging.docker_debug_manager import docker_debug_manager
from app.main import app

dbg_mgr_mod = importlib.import_module("app.debugging.docker_debug_manager")


INITIAL_JS = """\
function greet(name) {
  const prefix = 'Hello';
  return `${prefix}, ${name}!`;
}

const msg = greet('CodeSync');
console.log(msg);
"""

EDITED_JS_V2 = """\
function greet(name) {
  const prefix = 'Hi';
  const suffix = '!!!';
  return `${prefix}, ${name}${suffix}`;
}

const msg = greet('Phase7');
console.log(msg);
"""


def _setup_jwks(monkeypatch):
    issuer = "https://phase7-debug.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://phase7-debug.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "phase7-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_jwt(private_key, issuer: str, prefix: str, name: str) -> str:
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
            "user_metadata": {"full_name": name},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "phase7-key"},
    )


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
        self.stdout = _FakePipe([b"Hello, CodeSync!\n"])
        self.stderr = _FakePipe([b"Debugger listening on ws://127.0.0.1:9229/phase7\n"])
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
    def __init__(self, ws_url: str, on_event):
        self.ws_url = ws_url
        self.on_event = on_event
        self.closed = False

    async def connect(self) -> None:
        return None

    async def close(self) -> None:
        self.closed = True

    async def enable_debugging(self) -> None:
        await self.on_event(
            "Debugger.scriptParsed",
            {"scriptId": "s-p7", "url": "file:///workspace/src/app.js"},
        )

    async def run_if_waiting(self) -> None:
        await self.on_event(
            "Debugger.paused",
            {
                "reason": "breakpoint",
                "callFrames": [
                    {
                        "callFrameId": "cf-p7-0",
                        "functionName": "greet",
                        "url": "file:///workspace/src/app.js",
                        "location": {"scriptId": "s-p7", "lineNumber": 2, "columnNumber": 2},
                        "scopeChain": [],
                    }
                ],
            },
        )

    async def set_breakpoint_by_url(self, url_regex: str, line_1based: int) -> dict:
        return {"breakpointId": f"bp-{line_1based}", "locations": [{"lineNumber": line_1based - 1}]}

    async def remove_breakpoint(self, breakpoint_id: str) -> None:
        return None

    async def extract_frame_variables(self, call_frame: dict, max_depth: int = 2) -> list[dict]:
        return [{"name": "prefix", "value": "\"Hello\"", "type": "string", "expandable": False, "children": []}]

    async def resume(self) -> None:
        await self.on_event("Debugger.resumed", {})

    async def pause(self) -> None:
        await self.run_if_waiting()

    async def step_over(self) -> None:
        await self.run_if_waiting()

    async def step_into(self) -> None:
        await self.run_if_waiting()

    async def step_out(self) -> None:
        await self.run_if_waiting()


def _install_debug_mocks(monkeypatch):
    started_workdirs: list[str] = []

    async def fake_exec(*cmd, **kwargs):
        # Capture the workdir path passed via `-v <workdir>:/workspace:ro`
        for idx, tok in enumerate(cmd):
            if tok == "-v" and idx + 1 < len(cmd):
                mount_spec = str(cmd[idx + 1])
                workdir_path = mount_spec.rsplit(":/workspace", 1)[0]
                started_workdirs.append(workdir_path)
        return _FakeDebugProc()

    async def fake_discover(self, host_port: int, timeout_s: float = 6.0) -> str:
        return f"ws://127.0.0.1:{host_port}/phase7"

    async def fake_force_rm(name: str) -> None:
        return None

    def fake_remove_workdir(path: str) -> None:
        # Leave path inspection intact during assertions
        return None

    monkeypatch.setattr(dbg_mgr_mod, "is_docker_available", lambda: (True, "Mock Docker OK"))
    monkeypatch.setattr(dbg_mgr_mod.asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(dbg_mgr_mod.DockerDebugManager, "_discover_cdp_ws_url", fake_discover)
    monkeypatch.setattr(dbg_mgr_mod, "NodeCDPClient", _FakeCDPClient)
    monkeypatch.setattr(dbg_mgr_mod, "force_remove_container", fake_force_rm)
    monkeypatch.setattr(dbg_mgr_mod, "remove_temp_workdir", fake_remove_workdir)
    return started_workdirs


def _yjs_replace_doc(doc: pycrdt.Doc, new_content: str) -> bytes:
    """Create a real y-websocket update message replacing Y.Text('monaco') content."""
    ytext = doc.get("monaco", type=pycrdt.Text)
    before = doc.get_state()
    with doc.transaction():
        cur_len = len(str(ytext))
        if cur_len > 0:
            del ytext[:cur_len]
        if new_content:
            ytext += new_content
    upd = doc.get_update(before)
    return pycrdt.create_update_message(upd)


def _recv_until(ws, predicate, max_events: int = 35):
    events = []
    for _ in range(max_events):
        msg = ws.receive_json()
        events.append(msg)
        if predicate(msg):
            return msg, events
    raise AssertionError(f"Expected event not received. Collected: {[e.get('type') for e in events]}")


def _flush_with_sentinel(ws, marker_file: str):
    """Send an active_file ping so we can deterministically drain all previously queued events."""
    ws.send_json({"type": "active_file", "file_path": marker_file})
    _, events = _recv_until(
        ws,
        lambda m: m.get("type") == "presence"
        and any(c.get("active_file") == marker_file for c in m.get("collaborators", [])),
    )
    return events


def test_phase7_code_change_awareness_workflow(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    started_workdirs = _install_debug_mocks(monkeypatch)

    with TestClient(app) as client:
        tok_a = _mint_jwt(private_key, issuer, "deva", "Developer A")
        tok_b = _mint_jwt(private_key, issuer, "devb", "Developer B")
        tok_c = _mint_jwt(private_key, issuer, "devc", "Unrelated User C")
        h_a = {"Authorization": f"Bearer {tok_a}"}
        h_b = {"Authorization": f"Bearer {tok_b}"}
        h_c = {"Authorization": f"Bearer {tok_c}"}

        prof_b = client.get("/api/auth/me", headers=h_b).json()
        client.get("/api/auth/me", headers=h_c)

        proj = client.post(
            "/api/projects",
            headers=h_a,
            json={
                "name": f"Phase7_{uuid.uuid4().hex[:6]}",
                "programming_language": "JavaScript",
                "invite_emails": [prof_b["email"]],
            },
        ).json()
        pid = proj["id"]
        b_invs = client.get("/api/invitations/me", headers=h_b).json()
        b_inv_id = next(i["id"] for i in b_invs if i["project_id"] == pid)
        assert client.post(f"/api/invitations/{b_inv_id}/accept", headers=h_b).status_code == 200

        # Other unrelated project owned by User C (must never see Developer A's notifications)
        proj_c = client.post(
            "/api/projects",
            headers=h_c,
            json={"name": f"Other_{uuid.uuid4().hex[:6]}", "programming_language": "JavaScript"},
        ).json()
        pid_c = proj_c["id"]

        file_res = client.post(
            f"/api/projects/{pid}/files",
            headers=h_a,
            json={"path": "src/app.js", "content": INITIAL_JS, "language": "javascript"},
        )
        assert file_res.status_code == 201
        fid = file_res.json()["id"]
        room_id = f"{pid}:{fid}"

        with (
            client.websocket_connect(f"/ws/projects/{pid}?token={tok_a}") as ws_a,
            client.websocket_connect(f"/ws/projects/{pid}?token={tok_b}") as ws_b,
            client.websocket_connect(f"/ws/projects/{pid_c}?token={tok_c}") as ws_c,
            client.websocket_connect(f"/ws/yjs/{room_id}?token={tok_a}") as yjs_a,
            client.websocket_connect(f"/ws/yjs/{room_id}?token={tok_b}") as yjs_b,
        ):
            # Seed initial Yjs document matching INITIAL_JS (unchanged content must NOT mark stale)
            doc_a = pycrdt.Doc()
            doc_a.get("monaco", type=pycrdt.Text)
            yjs_a.send_bytes(_yjs_replace_doc(doc_a, INITIAL_JS))
            _ = yjs_b.receive_bytes()  # sync frame to peer B
            doc_b = pycrdt.Doc()
            doc_b.get("monaco", type=pycrdt.Text)
            # Apply initial state from doc_a update so doc_b matches CRDT clock
            doc_b.apply_update(doc_a.get_update())

            # 1. Developer A starts debugging -> backend captures SHA-256 hash of src/app.js
            ws_a.send_json(
                {
                    "type": "start-debug",
                    "entry_file": "src/app.js",
                    "breakpoints": [{"file_path": "src/app.js", "line": 3}],
                }
            )
            started_evt, _ = _recv_until(ws_a, lambda m: m.get("type") == "debug-started")
            orig_session_id = started_evt["session_id"]
            sess = docker_debug_manager.get_session(pid)
            assert sess is not None
            assert "src/app.js" in sess.source_versions
            assert sess.source_versions["src/app.js"]["file_id"] == fid
            assert len(sess.source_versions["src/app.js"]["original_hash"]) == 64
            assert sess.is_stale is False

            # 3. Multiple rapid edits by Developer B within <500ms debounce window -> SINGLE notification
            for step_suffix in ("a", "ab", "abc", "abcd"):
                yjs_b.send_bytes(_yjs_replace_doc(doc_b, INITIAL_JS.replace("Hello", f"Hi-{step_suffix}")))
                time.sleep(0.04)
            yjs_b.send_bytes(_yjs_replace_doc(doc_b, EDITED_JS_V2))

            # Wait slightly over 500ms debounce window so single debounced update settles
            time.sleep(0.68)

            # Assert Developer A received private `code-changed` + `debug-session-stale`
            events_a = _flush_with_sentinel(ws_a, "marker-1")
            code_changed_evts = [e for e in events_a if e.get("type") == "code-changed"]
            stale_evts = [e for e in events_a if e.get("type") == "debug-session-stale"]
            assert len(code_changed_evts) == 1, f"Expected 1 debounced code-changed event, got {len(code_changed_evts)}"
            assert len(stale_evts) == 1
            cc = code_changed_evts[0]
            assert cc["file_path"] == "src/app.js"
            assert cc["modified_by"] == "Developer B"
            assert cc["timestamp"]
            assert cc["changed_line_range"]["start_line"] >= 1
            assert cc["is_stale"] is True

            # 8. Developer B (non-owner) & Unrelated User C must NOT receive private `code-changed`
            events_b = _flush_with_sentinel(ws_b, "marker-b-1")
            assert not any(e.get("type") == "code-changed" for e in events_b)
            assert not any(e.get("type") == "debug-session-stale" for e in events_b)
            # General collaborator still sees general debug-session-status (with is_stale=True, private details omitted)
            status_b = [e for e in events_b if e.get("type") == "debug-session-status"]
            assert any(e.get("is_stale") is True and e.get("changed_files") == [] for e in status_b)

            events_c = _flush_with_sentinel(ws_c, "marker-c-1")
            assert not any(e.get("type") in ("code-changed", "debug-session-stale", "debug-started") for e in events_c)

            # 6. Dismiss notification does NOT restart debugging and preserves stale state
            ws_a.send_json({"type": "dismiss-code-change-notification", "session_id": orig_session_id})
            dismissed_status, _ = _recv_until(
                ws_a,
                lambda m: m.get("type") == "debug-session-status" and m.get("notification_dismissed") is True,
            )
            assert dismissed_status["session_id"] == orig_session_id
            assert dismissed_status["is_stale"] is True

            # 7. Refresh source view returns latest synchronized Yjs code WITHOUT restarting or clearing stale
            ws_a.send_json({"type": "refresh-source-view", "file_id": fid, "file_path": "src/app.js"})
            refreshed, _ = _recv_until(ws_a, lambda m: m.get("type") == "source-view-refreshed")
            assert refreshed["session_id"] == orig_session_id
            assert refreshed["is_stale"] is True
            app_refreshed = next(f for f in refreshed["files"] if f["file_path"] == "src/app.js")
            assert app_refreshed["content"] == EDITED_JS_V2

            # 4. Reverting file back to INITIAL_JS clears stale state (`debug-session-fresh`)
            yjs_b.send_bytes(_yjs_replace_doc(doc_b, INITIAL_JS))
            time.sleep(0.68)
            events_revert = _flush_with_sentinel(ws_a, "marker-revert")
            assert any(e.get("type") == "debug-session-fresh" for e in events_revert)
            assert sess.is_stale is False

            # 2. Developer A edits file during debugging -> stale state detected again
            doc_a.apply_update(doc_b.get_update())
            yjs_a.send_bytes(_yjs_replace_doc(doc_a, EDITED_JS_V2))
            time.sleep(0.68)
            events_dev_a_edit = _flush_with_sentinel(ws_a, "marker-a-edit")
            dev_a_cc = [e for e in events_dev_a_edit if e.get("type") == "code-changed"]
            assert len(dev_a_cc) == 1
            assert dev_a_cc[0]["modified_by"] == "Developer A"
            assert sess.is_stale is True

            # 9. Unauthorized collaborator (Developer B) cannot restart Developer A's debug session
            ws_b.send_json({"type": "restart-debug", "entry_file": "src/app.js"})
            err_b, _ = _recv_until(ws_b, lambda m: m.get("type") == "debug-error")
            assert "Permission denied" in err_b["message"]
            assert docker_debug_manager.get_session(pid).session_id == orig_session_id

            # 5. Developer A clicks Restart Debugging -> new session with latest EDITED_JS_V2, fresh hashes, stale cleared
            ws_a.send_json({"type": "restart-debug", "entry_file": "src/app.js"})
            restarted, _ = _recv_until(ws_a, lambda m: m.get("type") == "debug-session-restarted")
            assert restarted["session_id"] != orig_session_id
            assert restarted["is_stale"] is False
            assert restarted["changed_files"] == []
            assert len(started_workdirs) >= 2
            latest_workdir_file = open(f"{started_workdirs[-1]}/src/app.js", encoding="utf-8").read()
            assert latest_workdir_file == EDITED_JS_V2

            # Clean stop
            ws_a.send_json({"type": "stop-debug"})
            _recv_until(ws_a, lambda m: m.get("type") == "debug-stopped")
