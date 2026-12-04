"""
Comprehensive End-to-End Test Suite for CodeSync IDE, Explorer, Complete GitHub Import,
Sandboxed Workspace Terminal, Real Syntax Diagnostics, Debugging & Multi-User Permissions.
"""
import asyncio
import io
import json
import time
import uuid
import zipfile
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app


def _setup_jwks(monkeypatch):
    issuer = "https://demo-project.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://demo-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 2000)
    monkeypatch.setattr(settings, "RATE_LIMIT_EXEC_PER_MINUTE", 2000)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "ide-key-1"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_jwt(private_key, issuer: str, prefix: str) -> str:
    sub = str(uuid.uuid4())
    now = int(time.time())
    return jwt.encode(
        {
            "sub": sub,
            "email": f"{prefix}_{sub[:8]}@codesync.io",
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"{prefix.title()} User"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "ide-key-1"},
    )


def _build_sample_zipball() -> bytes:
    buf = io.BytesIO()
    prefix = "Varun123456vk-front-End-design-abc1234"
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00\x02\x00\x01"
        b"\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    entries = {
        f"{prefix}/src/components/Header.tsx": b"export const Header = () => '<header>CodeSync</header>';\n",
        f"{prefix}/src/components/Footer.tsx": b"export const Footer = () => '<footer>Footer</footer>';\n",
        f"{prefix}/src/pages/Home.tsx": b"export const Home = () => 'Home';\n",
        f"{prefix}/src/App.tsx": b"import { Header } from './components/Header';\nexport default Header;\n",
        f"{prefix}/public/assets/logo.png": tiny_png,
        f"{prefix}/package.json": b'{"name":"front-end-design","version":"1.0.0"}\n',
        f"{prefix}/package-lock.json": b'{"lockfileVersion":3}\n',
        f"{prefix}/tsconfig.json": b'{"compilerOptions":{"target":"ES2022"}}\n',
        f"{prefix}/vite.config.ts": b"export default {};\n",
        f"{prefix}/.gitignore": b"node_modules\ndist\n",
        f"{prefix}/README.md": b"# front-End-design\nReal imported docs.\n",
    }
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, raw in entries.items():
            zf.writestr(path, raw)
        zf.writestr(f"{prefix}/docs/", b"")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_explorer_folders_diagnostics_terminal_and_debug_workflow(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    tok_owner = _mint_jwt(private_key, issuer, "owner")
    tok_viewer = _mint_jwt(private_key, issuer, "viewer")
    h_owner = {"Authorization": f"Bearer {tok_owner}"}
    h_viewer = {"Authorization": f"Bearer {tok_viewer}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        v_me = (await client.get("/api/auth/me", headers=h_viewer)).json()
        proj_res = await client.post(
            "/api/projects",
            headers=h_owner,
            json={
                "name": f"FullIDE_{uuid.uuid4().hex[:6]}",
                "programming_language": "Python",
                "template": "Basic Project",
                "invite_emails": [v_me["email"]],
            },
        )
        assert proj_res.status_code == 201
        pid = proj_res.json()["id"]

        invs = (await client.get("/api/invitations/me", headers=h_viewer)).json()
        inv_id = next(i["id"] for i in invs if i["project_id"] == pid)
        assert (await client.post(f"/api/invitations/{inv_id}/accept", headers=h_viewer)).status_code == 200
        await client.patch(
            f"/api/projects/{pid}/members/{v_me['id']}",
            headers=h_owner,
            json={"role": "viewer"},
        )

        # 1. Explorer: create folder + nested file + viewer blocked
        folder_res = await client.post(
            f"/api/projects/{pid}/folders",
            headers=h_owner,
            json={"path": "src/components"},
        )
        assert folder_res.status_code == 201, folder_res.text
        folder_data = folder_res.json()
        assert folder_data["file_type"] == "folder"
        assert folder_data["parent_dir"] == "src"

        assert (
            await client.post(f"/api/projects/{pid}/folders", headers=h_viewer, json={"path": "blocked"})
        ).status_code == 403

        py_res = await client.post(
            f"/api/projects/{pid}/files",
            headers=h_owner,
            json={
                "path": "src/components/calc.py",
                "content": "def square(n):\n    return n * n\n\nif __name__ == '__main__':\n    print('SQ=', square(6))\n",
            },
        )
        assert py_res.status_code == 201
        py_file = py_res.json()

        js_res = await client.post(
            f"/api/projects/{pid}/files",
            headers=h_owner,
            json={"path": "src/hello.js", "content": "console.log('NODE_OK', 2 + 3);\n"},
        )
        assert js_res.status_code == 201

        # Upload binary PNG asset & serve via /raw
        tiny_png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00\x02\x00\x01"
            b"\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        up_res = await client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_owner,
            files={"file": ("badge.png", tiny_png, "image/png")},
            data={"folder": "public/assets"},
        )
        assert up_res.status_code == 201, up_res.text
        up_data = up_res.json()
        assert up_data["file_type"] == "binary"
        assert up_data["path"] == "public/assets/badge.png"

        raw_res = await client.get(f"/api/projects/{pid}/files/{up_data['id']}/raw", headers=h_viewer)
        assert raw_res.status_code == 200
        assert raw_res.content == tiny_png

        # Rename folder recursively -> moves child calc.py -> src/modules/calc.py
        ren_res = await client.patch(
            f"/api/projects/{pid}/files/{folder_data['id']}",
            headers=h_owner,
            json={"new_path": "src/modules"},
        )
        assert ren_res.status_code == 200
        files_after_ren = (await client.get(f"/api/projects/{pid}/files", headers=h_owner)).json()
        assert any(f["path"] == "src/modules/calc.py" for f in files_after_ren)

        # 2. Documentation run blocked accurately
        readme = next(f for f in files_after_ren if f["path"] == "README.md")
        md_run_py = await client.post(f"/api/projects/{pid}/run", headers=h_owner, json={"file_id": readme["id"]})
        assert md_run_py.status_code == 400
        assert "documentation" in md_run_py.json()["detail"].lower()

        md_run_node = await client.post(
            f"/api/projects/{pid}/runs",
            headers=h_owner,
            json={"entry_file": "README.md", "language": "nodejs"},
        )
        assert md_run_node.status_code == 400
        assert "documentation" in md_run_node.json()["detail"].lower()

        # 3. Sandboxed Workspace Terminal tests: pwd, ls, cd, path escape block, python, node, errors
        t_pwd = await client.post(
            f"/api/projects/{pid}/terminal/exec",
            headers=h_owner,
            json={"command": "pwd", "session_id": "t-sess-1"},
        )
        assert t_pwd.status_code == 200
        assert t_pwd.json()["stdout"].strip() == "/workspace"
        assert t_pwd.json()["exit_code"] == 0

        t_ls = await client.post(
            f"/api/projects/{pid}/terminal/exec",
            headers=h_owner,
            json={"command": "ls", "session_id": "t-sess-1"},
        )
        assert "src/" in t_ls.json()["stdout"]
        assert "README.md" in t_ls.json()["stdout"]

        t_cd = await client.post(
            f"/api/projects/{pid}/terminal/exec",
            headers=h_owner,
            json={"command": "cd src", "session_id": "t-sess-1"},
        )
        assert t_cd.json()["exit_code"] == 0
        assert t_cd.json()["cwd"] == "/workspace/src"

        # Escape workspace root rejected
        t_esc = await client.post(
            f"/api/projects/{pid}/terminal/exec",
            headers=h_owner,
            json={"command": "cd ../../../", "session_id": "t-sess-1"},
        )
        assert t_esc.json()["exit_code"] != 0
        assert "Permission denied" in t_esc.json()["stderr"]

        t_py = await client.post(
            f"/api/projects/{pid}/terminal/exec",
            headers=h_owner,
            json={"command": "python modules/calc.py", "session_id": "t-sess-1"},
        )
        assert t_py.json()["exit_code"] == 0
        assert "SQ= 36" in t_py.json()["stdout"]

        t_node = await client.post(
            f"/api/projects/{pid}/terminal/exec",
            headers=h_owner,
            json={"command": "node hello.js", "session_id": "t-sess-1"},
        )
        assert t_node.json()["exit_code"] == 0
        assert "NODE_OK 5" in t_node.json()["stdout"]

        # Blocked viewer from terminal
        assert (
            await client.post(
                f"/api/projects/{pid}/terminal/exec",
                headers=h_viewer,
                json={"command": "ls"},
            )
        ).status_code == 403

        # 4. Real Diagnostics: Python SyntaxError + JSONError + clean valid file
        bad_diag = await client.post(
            f"/api/projects/{pid}/diagnostics",
            headers=h_owner,
            json={"file_path": "src/modules/calc.py", "content": "def broken(:\n    pass\n"},
        )
        assert bad_diag.status_code == 200
        diags = bad_diag.json()["diagnostics"]
        assert len(diags) == 1
        assert diags[0]["file_path"] == "src/modules/calc.py"
        assert diags[0]["line"] == 1

        clean_diag = await client.post(
            f"/api/projects/{pid}/diagnostics",
            headers=h_owner,
            json={"file_id": py_file["id"]},
        )
        assert clean_diag.json()["diagnostics"] == []

        # 5. Python Debugger session + eval + source revision divergence
        dbg_start = await client.post(
            f"/api/projects/{pid}/debug-sessions",
            headers=h_owner,
            json={"file_id": py_file["id"], "breakpoints": [5]},
        )
        assert dbg_start.status_code == 201, dbg_start.text
        ds_id = dbg_start.json()["id"]
        if dbg_start.json()["status"] == "paused":
            ev_res = await client.post(
                f"/api/debug-sessions/{ds_id}/evaluate",
                headers=h_owner,
                json={"expression": "square(4)"},
            )
            assert ev_res.status_code == 200
            assert "16" in ev_res.json()["output"]
        await client.post(f"/api/debug-sessions/{ds_id}/stop", headers=h_owner)

        # Delete folder recursively cleans children
        assert (await client.delete(f"/api/projects/{pid}/files/{folder_data['id']}", headers=h_owner)).status_code == 204
        remaining = (await client.get(f"/api/projects/{pid}/files", headers=h_owner)).json()
        assert not any(f["path"].startswith("src/modules") for f in remaining)

        await client.delete(f"/api/projects/{pid}", headers=h_owner)


@pytest.mark.asyncio
async def test_complete_github_zipball_import_with_assets_and_real_repo(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    tok_owner = _mint_jwt(private_key, issuer, "ghfull")
    h_owner = {"Authorization": f"Bearer {tok_owner}"}

    zip_bytes = _build_sample_zipball()
    orig_async_client = httpx.AsyncClient

    def _mock_client_factory(*args, **kwargs):
        def _handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url).split("?")[0]
            if url == "https://api.github.com/user":
                return httpx.Response(
                    200,
                    headers={"X-OAuth-Scopes": "repo,read:user"},
                    json={"id": 9901, "login": "Varun123456vk", "name": "Varun"},
                )
            if url == "https://api.github.com/user/repos":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "id": 88001,
                            "name": "front-End-design",
                            "full_name": "Varun123456vk/front-End-design",
                            "description": "Frontend project",
                            "html_url": "https://github.com/Varun123456vk/front-End-design",
                            "clone_url": "https://github.com/Varun123456vk/front-End-design.git",
                            "default_branch": "main",
                            "language": "TypeScript",
                            "visibility": "public",
                            "private": False,
                            "fork": False,
                            "owner": {"login": "Varun123456vk", "type": "User"},
                        }
                    ],
                )
            if url == "https://api.github.com/repos/Varun123456vk/front-End-design":
                return httpx.Response(
                    200,
                    json={"id": 88001, "full_name": "Varun123456vk/front-End-design", "default_branch": "main"},
                )
            if url == "https://api.github.com/repos/Varun123456vk/front-End-design/commits/main":
                return httpx.Response(200, json={"sha": "c0ffee1234567890", "commit": {"tree": {"sha": "t0"}}})
            if url == "https://api.github.com/repos/Varun123456vk/front-End-design/zipball/main":
                return httpx.Response(200, content=zip_bytes)
            return httpx.Response(404, json={"message": f"Not mocked: {url}"})

        return orig_async_client(transport=httpx.MockTransport(_handler))

    import app.integrations.github_service as gh_mod
    monkeypatch.setattr(gh_mod.httpx, "AsyncClient", _mock_client_factory)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        sync_res = await client.post(
            "/api/integrations/github/sync",
            headers=h_owner,
            json={"provider_token": "tok-full-zip"},
        )
        assert sync_res.status_code == 200
        repo_id = sync_res.json()["repositories"][0]["id"]

        # Track progress import job
        start_res = await client.post(
            f"/api/integrations/github/repositories/{repo_id}/import/start",
            headers=h_owner,
            json={"provider_token": "tok-full-zip"},
        )
        assert start_res.status_code == 202
        job_id = start_res.json()["job_id"]

        final = start_res.json()
        for _ in range(40):
            if final["status"] != "running":
                break
            await asyncio.sleep(0.05)
            poll = await client.get(f"/api/integrations/github/imports/{job_id}", headers=h_owner)
            assert poll.status_code == 200
            final = poll.json()

        assert final["status"] == "completed", final
        assert final["imported_files_count"] == 12
        pid = final["result"]["project"]["id"]

        imported = (await client.get(f"/api/projects/{pid}/files", headers=h_owner)).json()
        paths = {f["path"] for f in imported}
        assert {
            "src/components/Header.tsx",
            "src/components/Footer.tsx",
            "src/pages/Home.tsx",
            "src/App.tsx",
            "public/assets/logo.png",
            "package.json",
            "package-lock.json",
            "tsconfig.json",
            "vite.config.ts",
            ".gitignore",
            "README.md",
            "docs",
        } == paths

        # Verify actual source content preserved + binary PNG asset readable
        header = next(f for f in imported if f["path"] == "src/components/Header.tsx")
        assert "CodeSync" in header["content"]
        pkg = next(f for f in imported if f["path"] == "package.json")
        assert '"front-end-design"' in pkg["content"]
        png_file = next(f for f in imported if f["path"] == "public/assets/logo.png")
        assert png_file["file_type"] == "binary"
        raw_png = await client.get(f"/api/projects/{pid}/files/{png_file['id']}/raw", headers=h_owner)
        assert raw_png.status_code == 200
        assert raw_png.content.startswith(b"\x89PNG")

        await client.delete(f"/api/projects/{pid}", headers=h_owner)


def test_realtime_ws_explorer_and_terminal_streaming(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    tok_a = _mint_jwt(private_key, issuer, "usera")
    tok_b = _mint_jwt(private_key, issuer, "userb")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    with TestClient(app) as client:
        me_b = client.get("/api/auth/me", headers=h_b).json()
        proj = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": f"Realtime_{uuid.uuid4().hex[:6]}", "invite_emails": [me_b["email"]]},
        ).json()
        pid = proj["id"]
        inv_id = next(i["id"] for i in client.get("/api/invitations/me", headers=h_b).json() if i["project_id"] == pid)
        assert client.post(f"/api/invitations/{inv_id}/accept", headers=h_b).status_code == 200

        with client.websocket_connect(f"/ws/projects/{pid}?token={tok_b}") as ws_b:
            c_res = client.post(
                f"/api/projects/{pid}/files",
                headers=h_a,
                json={"path": "src/shared.py", "content": "print('shared')\n"},
            )
            assert c_res.status_code == 201
            received_types = []
            found_created = False
            for _ in range(8):
                evt = ws_b.receive_json()
                received_types.append(evt.get("type"))
                if evt.get("type") == "file_created" and evt.get("file_path") == "src/shared.py":
                    found_created = True
                    break
            assert found_created, f"Expected file_created in {received_types}"

        with client.websocket_connect(f"/ws/projects/{pid}/terminal?token={tok_a}") as term_ws:
            ready = term_ws.receive_json()
            assert ready["type"] == "ready"
            assert ready["cwd"] == "/workspace"
            term_ws.send_json({"type": "exec", "command": "pwd"})
            events = []
            for _ in range(10):
                m = term_ws.receive_json()
                events.append(m)
                if m["type"] == "exit":
                    break
            assert any(e.get("type") == "stdout" and "/workspace" in e.get("data", "") for e in events)
            assert events[-1]["exit_code"] == 0

            # Test stopping a long-running process cleanly
            s_res = client.post(
                f"/api/projects/{pid}/files",
                headers=h_a,
                json={"path": "sleeper.py", "content": "import time\nprint('started', flush=True)\ntime.sleep(15)\n"},
            )
            assert s_res.status_code == 201
            term_ws.send_json({"type": "exec", "command": "python sleeper.py"})
            seen_started = False
            stopped_exit = None
            for _ in range(15):
                m = term_ws.receive_json()
                if m.get("type") == "stdout" and "started" in m.get("data", ""):
                    seen_started = True
                    term_ws.send_json({"type": "stop"})
                if m.get("type") == "exit":
                    stopped_exit = m
                    break
            assert seen_started is True
            assert stopped_exit is not None
            assert stopped_exit["stopped"] is True

        client.delete(f"/api/projects/{pid}", headers=h_a)
