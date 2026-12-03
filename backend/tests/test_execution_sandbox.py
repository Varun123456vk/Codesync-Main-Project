"""
Tests for Phase 5 Secure Docker Sandbox Execution Service:
- Security flags & limits (no network, non-root, memory/cpu/pids caps, read-only rootfs, no socket)
- Path traversal protection & invalid entry file / unsupported runtime rejection
- Run/Stop lifecycle, stdout/stderr streaming, syntax/runtime error, timeout, temp/container cleanup
- Authorization (401 unauthenticated, 403 non-member & viewer)
- Authenticated WebSocket /ws/runs/{run_id} streaming
- Optional live Docker container integration tests when Docker daemon is available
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
from httpx import AsyncClient, ASGITransport
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.execution.run_models import RunStatus
from app.execution.sandbox_manager import (
    build_docker_run_command,
    is_docker_available,
    normalize_language,
    validate_project_bundle,
)
from app.main import app


def _setup_test_jwks(monkeypatch):
    issuer = "https://demo-project.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://demo-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1000)
    monkeypatch.setattr(settings, "RATE_LIMIT_EXEC_PER_MINUTE", 1000)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "exec-key-1"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_token(private_key, issuer: str, prefix: str) -> str:
    sb_uid = str(uuid.uuid4())
    now = int(time.time())
    return jwt.encode(
        {
            "sub": sb_uid,
            "email": f"{prefix}_{sb_uid[:8]}@codesync.io",
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"{prefix.title()} Dev"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "exec-key-1"},
    )


def test_docker_security_flags_and_path_validation():
    cmd = build_docker_run_command("codesync-run-123", "/tmp/codesync_work", "src/index.js")
    assert "--network=none" in cmd
    assert "--user=10001:10001" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd
    assert "--read-only" in cmd
    assert any(arg.startswith("--memory=128m") for arg in cmd)
    assert any(arg.startswith("--cpus=0.5") for arg in cmd)
    assert any(arg.startswith("--pids-limit=64") for arg in cmd)
    assert "/var/run/docker.sock" not in " ".join(cmd)

    # Path traversal rejected
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        validate_project_bundle([("src/index.js", "console.log(1)")], "../etc/passwd")
    assert exc.value.status_code == 400

    # Invalid missing entry file rejected
    with pytest.raises(HTTPException) as exc2:
        validate_project_bundle([("src/index.js", "console.log(1)")], "src/missing.js")
    assert exc2.value.status_code == 400

    # Python explicitly rejected in Phase 5 Node.js sandbox
    with pytest.raises(HTTPException) as exc3:
        normalize_language("python", "src/main.py")
    assert exc3.value.status_code == 400


class _FakeStream:
    def __init__(self, lines: list[bytes]):
        self._lines = list(lines)

    async def readline(self) -> bytes:
        await asyncio.sleep(0.01)
        if self._lines:
            return self._lines.pop(0)
        return b""


class _FakeDockerProcess:
    def __init__(self, stdout_lines: list[bytes], stderr_lines: list[bytes], returncode: int = 0, hang: bool = False):
        self.stdout = _FakeStream(stdout_lines)
        self.stderr = _FakeStream(stderr_lines)
        self._rc = returncode
        self._hang = hang
        self.returncode = None
        self.killed = False

    async def wait(self) -> int:
        if self._hang:
            while not self.killed:
                await asyncio.sleep(0.05)
            self.returncode = -9
            return -9
        await asyncio.sleep(0.05)
        self.returncode = self._rc
        return self._rc

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9


async def _wait_for_run_status(
    client: AsyncClient,
    run_id: str,
    headers: dict,
    expected: set[str],
    timeout: float = 4.0,
) -> dict:
    deadline = time.monotonic() + timeout
    last_data: dict = {}
    while time.monotonic() < deadline:
        resp = await client.get(f"/api/runs/{run_id}", headers=headers)
        last_data = resp.json()
        if last_data.get("status") in expected:
            return last_data
        await asyncio.sleep(0.05)
    return last_data


@pytest.mark.asyncio
async def test_sandbox_run_lifecycle_permissions_and_cleanup(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    owner_tok = _mint_token(private_key, issuer, "owner")
    outsider_tok = _mint_token(private_key, issuer, "outsider")
    viewer_tok = _mint_token(private_key, issuer, "viewer")

    owner_h = {"Authorization": f"Bearer {owner_tok}"}
    outsider_h = {"Authorization": f"Bearer {outsider_tok}"}
    viewer_h = {"Authorization": f"Bearer {viewer_tok}"}

    removed_containers: list[str] = []
    removed_dirs: list[str] = []

    async def _fake_rm(name: str):
        removed_containers.append(name)

    def _fake_rmtree(workdir: str | None):
        if workdir:
            removed_dirs.append(workdir)
        if workdir and os.path.exists(workdir):
            import shutil
            shutil.rmtree(workdir, ignore_errors=True)

    runner_mod = importlib.import_module("app.execution.container_runner")
    monkeypatch.setattr(runner_mod, "is_docker_available", lambda: (True, "Docker 27.0"))
    monkeypatch.setattr(runner_mod, "force_remove_container", _fake_rm)
    monkeypatch.setattr(runner_mod, "remove_temp_workdir", _fake_rmtree)

    scenario = {"mode": "success"}

    async def _fake_subproc(*args, **kwargs):
        if scenario["mode"] == "success":
            return _FakeDockerProcess([b"Server started successfully\n"], [b""], returncode=0)
        if scenario["mode"] == "syntax_error":
            return _FakeDockerProcess([], [b"SyntaxError: Unexpected token\n"], returncode=1)
        if scenario["mode"] == "timeout":
            return _FakeDockerProcess([], [], hang=True)
        return _FakeDockerProcess([b"tick\n"], [], hang=True)

    monkeypatch.setattr(runner_mod.asyncio, "create_subprocess_exec", _fake_subproc)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Provision viewer profile & create JS project
        v_me = (await client.get("/api/auth/me", headers=viewer_h)).json()
        proj = (
            await client.post(
                "/api/projects",
                headers=owner_h,
                json={
                    "name": f"NodeSandbox_{uuid.uuid4().hex[:6]}",
                    "programming_language": "JavaScript",
                    "template": "Basic Project",
                    "invite_emails": [v_me["email"]],
                },
            )
        ).json()
        pid = proj["id"]
        v_invs = (await client.get("/api/invitations/me", headers=viewer_h)).json()
        v_inv_id = next(i["id"] for i in v_invs if i["project_id"] == pid)
        assert (await client.post(f"/api/invitations/{v_inv_id}/accept", headers=viewer_h)).status_code == 200
        await client.patch(
            f"/api/projects/{pid}/members/{v_me['id']}",
            headers=owner_h,
            json={"role": "viewer"},
        )

        # 1. Unauthorized & non-member & viewer blocked
        assert (await client.post(f"/api/projects/{pid}/runs", json={"entry_file": "src/index.js", "language": "nodejs"})).status_code == 401
        assert (await client.post(f"/api/projects/{pid}/runs", headers=outsider_h, json={"entry_file": "src/index.js", "language": "nodejs"})).status_code == 403
        assert (await client.post(f"/api/projects/{pid}/runs", headers=viewer_h, json={"entry_file": "src/index.js", "language": "nodejs"})).status_code == 403

        # 2. Successful Node.js run + container/temp cleanup
        scenario["mode"] = "success"
        r_ok = await client.post(
            f"/api/projects/{pid}/runs",
            headers=owner_h,
            json={"entry_file": "src/index.js", "language": "nodejs", "timeout_seconds": 5},
        )
        assert r_ok.status_code == 201, r_ok.text
        run_id = r_ok.json()["run_id"]
        status_ok = await _wait_for_run_status(client, run_id, owner_h, {RunStatus.COMPLETED.value})
        assert status_ok["status"] == RunStatus.COMPLETED.value, status_ok
        assert status_ok["exit_code"] == 0
        assert len(removed_containers) >= 1
        assert len(removed_dirs) >= 1 and not os.path.exists(removed_dirs[-1])

        # 3. Syntax / runtime error
        scenario["mode"] = "syntax_error"
        r_err = await client.post(
            f"/api/projects/{pid}/runs",
            headers=owner_h,
            json={"entry_file": "src/index.js", "language": "nodejs", "timeout_seconds": 5},
        )
        assert r_err.status_code == 201
        status_err = await _wait_for_run_status(
            client, r_err.json()["run_id"], owner_h, {RunStatus.FAILED.value}
        )
        assert status_err["status"] == RunStatus.FAILED.value, status_err
        assert status_err["exit_code"] == 1

        # 4. Infinite loop timeout
        scenario["mode"] = "timeout"
        r_to = await client.post(
            f"/api/projects/{pid}/runs",
            headers=owner_h,
            json={"entry_file": "src/index.js", "language": "nodejs", "timeout_seconds": 1},
        )
        assert r_to.status_code == 201
        status_to = await _wait_for_run_status(
            client, r_to.json()["run_id"], owner_h, {RunStatus.TIMED_OUT.value}, timeout=5.0
        )
        assert status_to["status"] == RunStatus.TIMED_OUT.value, status_to

        # 5. Stop running execution
        scenario["mode"] = "stop"
        r_stop_start = await client.post(
            f"/api/projects/{pid}/runs",
            headers=owner_h,
            json={"entry_file": "src/index.js", "language": "nodejs", "timeout_seconds": 10},
        )
        assert r_stop_start.status_code == 201
        stop_rid = r_stop_start.json()["run_id"]
        await _wait_for_run_status(client, stop_rid, owner_h, {RunStatus.RUNNING.value})
        stopped = await client.post(f"/api/runs/{stop_rid}/stop", headers=owner_h)
        assert stopped.status_code == 200
        assert stopped.json()["status"] == RunStatus.STOPPED.value

        # 6. Run history persisted
        hist = await client.get(f"/api/projects/{pid}/runs", headers=owner_h)
        assert hist.status_code == 200
        assert len(hist.json()) >= 4

        await client.delete(f"/api/projects/{pid}", headers=owner_h)


def test_websocket_run_streaming_and_auth(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    owner_tok = _mint_token(private_key, issuer, "wsowner")
    outsider_tok = _mint_token(private_key, issuer, "wsoutsider")
    owner_h = {"Authorization": f"Bearer {owner_tok}"}

    runner_mod = importlib.import_module("app.execution.container_runner")
    monkeypatch.setattr(runner_mod, "is_docker_available", lambda: (True, "Docker 27.0"))

    async def _fake_subproc(*args, **kwargs):
        return _FakeDockerProcess([b"hello from docker\n"], [b"warn line\n"], returncode=0)

    monkeypatch.setattr(runner_mod.asyncio, "create_subprocess_exec", _fake_subproc)

    with TestClient(app) as client:
        proj = client.post(
            "/api/projects",
            headers=owner_h,
            json={
                "name": f"WSRun_{uuid.uuid4().hex[:6]}",
                "programming_language": "JavaScript",
                "template": "Basic Project",
            },
        ).json()
        pid = proj["id"]
        run = client.post(
            f"/api/projects/{pid}/runs",
            headers=owner_h,
            json={"entry_file": "src/index.js", "language": "nodejs", "timeout_seconds": 5},
        ).json()
        rid = run["run_id"]

        # Outsider cannot subscribe to run WebSocket
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/runs/{rid}?token={outsider_tok}"):
                pass

        # Authorized owner receives streamed stdout/stderr/completed events
        events = []
        with client.websocket_connect(f"/ws/runs/{rid}?token={owner_tok}") as ws:
            for _ in range(6):
                ev = ws.receive_json()
                events.append(ev)
                if ev.get("type") in ("completed", "failed", "stopped", "timeout"):
                    break

        types = [e.get("type") for e in events]
        assert "stdout" in types or "completed" in types
        client.delete(f"/api/projects/{pid}", headers=owner_h)


@pytest.mark.skipif(not is_docker_available()[0], reason="Docker daemon is not available on host")
@pytest.mark.asyncio
async def test_live_docker_nodejs_execution(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    tok = _mint_token(private_key, issuer, "live_docker")
    h = {"Authorization": f"Bearer {tok}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        proj = (
            await client.post(
                "/api/projects",
                headers=h,
                json={"name": f"LiveDocker_{uuid.uuid4().hex[:6]}", "programming_language": "JavaScript"},
            )
        ).json()
        pid = proj["id"]
        run = (
            await client.post(
                f"/api/projects/{pid}/runs",
                headers=h,
                json={"entry_file": "src/index.js", "language": "nodejs", "timeout_seconds": 10},
            )
        ).json()
        await asyncio.sleep(2.0)
        res = (await client.get(f"/api/runs/{run['run_id']}", headers=h)).json()
        assert res["status"] == RunStatus.COMPLETED.value
        assert res["exit_code"] == 0
        await client.delete(f"/api/projects/{pid}", headers=h)
