"""
Comprehensive tests for CodeSync Multi-Language Execution Engine, Project Build Inspection,
Controlled Web Preview, Multi-Account Execution Isolation, and CodeSync Local Agent.
"""
import importlib.util
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import json
from http.server import ThreadingHTTPServer
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.execution.runtime_registry import detect_language_from_path, get_runtime_registry_snapshot
from app.main import app


def _setup_jwks(monkeypatch):
    issuer = "https://multilang-test.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://multilang-test.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1000)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "ml-key"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [jwk]})
    return private_key, issuer


def _mint_user(client: TestClient, private_key, issuer: str, tag: str):
    now = int(time.time())
    sub = str(uuid.uuid4())
    email = f"{tag}_{uuid.uuid4().hex[:6]}@gmail.com"
    token = jwt.encode(
        {
            "sub": sub,
            "email": email,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"Dev {tag}"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "ml-key"},
    )
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    return token, headers, me.json()


def test_runtime_registry_and_language_detection_are_honest():
    snap = {r.id: r for r in get_runtime_registry_snapshot()}
    assert snap["python"].installed is True
    assert snap["javascript"].installed is True
    assert snap["sql"].installed is True
    assert snap["html"].installed is True

    # Documentation must never be marked executable
    doc = detect_language_from_path("README.md")
    assert doc["executable"] is False
    assert doc["monaco_language"] == "markdown"

    for ext, expected_lang in [
        ("main.py", "python"),
        ("app.js", "javascript"),
        ("index.ts", "typescript"),
        ("Main.java", "java"),
        ("main.c", "c"),
        ("main.cpp", "cpp"),
        ("main.go", "go"),
        ("Program.cs", "csharp"),
        ("index.php", "php"),
        ("query.sql", "sql"),
        ("run.sh", "bash"),
    ]:
        info = detect_language_from_path(ext)
        assert info["language"] == expected_lang
        assert info["executable"] is True


def test_multilang_execution_preview_and_two_account_isolation(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    with TestClient(app) as client:
        tok_a, h_a, user_a = _mint_user(client, private_key, issuer, "owner_ml")
        tok_b, h_b, user_b = _mint_user(client, private_key, issuer, "viewer_ml")

        # Runtime status endpoint reports real probed runtimes
        rt = client.get("/api/runs/runtime-status", headers=h_a)
        assert rt.status_code == 200
        rt_data = rt.json()
        assert "python" in rt_data["installed_languages"]
        assert "javascript" in rt_data["installed_languages"]
        assert isinstance(rt_data["runtimes"], list)

        # Create project & populate multi-language + web files
        proj = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": f"MultiLang_{uuid.uuid4().hex[:6]}", "programming_language": "Python"},
        ).json()
        pid = proj["id"]

        files_to_create = [
            ("README.md", "# Docs\nDo not execute as Python"),
            ("main.py", 'print("Hello from CodeSync")'),
            ("buggy.py", "def f():\n    return 1 / 0\nf()"),
            ("slow.py", "import time\ntime.sleep(4)\nprint('done')"),
            ("app.js", 'console.log("Hello from CodeSync")'),
            ("query.sql", "CREATE TABLE items(msg TEXT); INSERT INTO items VALUES ('Hello from CodeSync'); SELECT msg FROM items;"),
            ("package.json", '{"name": "demo", "scripts": {"start": "node app.js"}}'),
            ("requirements.txt", "pytest\n"),
            ("index.html", '<!doctype html><html><head><link rel="stylesheet" href="styles.css"></head><body><h1>Hello Preview</h1><script src="app.js"></script></body></html>'),
            ("styles.css", "body { color: #242821; }"),
            ("Main.java", 'public class Main { public static void main(String[] args) { System.out.println("Hello from CodeSync"); } }'),
        ]
        existing_files = {
            f["path"]: f["id"]
            for f in client.get(f"/api/projects/{pid}/files", headers=h_a).json()
        }
        for path, content in files_to_create:
            if path in existing_files:
                r = client.patch(
                    f"/api/projects/{pid}/files/{existing_files[path]}",
                    headers=h_a,
                    json={"content": content},
                )
                assert r.status_code == 200, r.text
            else:
                r = client.post(f"/api/projects/{pid}/files", headers=h_a, json={"path": path, "content": content})
                assert r.status_code == 201, r.text

        # Build inspection detects config files, profiles, and multiple entry points
        bi = client.get(f"/api/projects/{pid}/build-info", headers=h_a)
        assert bi.status_code == 200
        bi_data = bi.json()
        assert "package.json" in bi_data["config_files"]
        assert "requirements.txt" in bi_data["config_files"]
        assert any(ep["path"] == "main.py" for ep in bi_data["entry_points"])
        assert any(ep["path"] == "app.js" for ep in bi_data["entry_points"])

        # 1. Python real execution
        py_res = client.post(f"/api/projects/{pid}/execute", headers=h_a, json={"entry_file": "main.py"})
        assert py_res.status_code == 200
        assert py_res.json()["status"] == "completed"
        assert py_res.json()["exit_code"] == 0
        assert "Hello from CodeSync" in py_res.json()["stdout"]

        # 2. Python error diagnostics
        err_res = client.post(f"/api/projects/{pid}/execute", headers=h_a, json={"entry_file": "buggy.py"})
        assert err_res.status_code == 200
        assert err_res.json()["status"] == "failed"
        assert len(err_res.json()["diagnostics"]) >= 1

        # 3. Timeout enforcement
        to_res = client.post(
            f"/api/projects/{pid}/execute",
            headers=h_a,
            json={"entry_file": "slow.py", "timeout_seconds": 1},
        )
        assert to_res.status_code == 200
        assert to_res.json()["status"] == "timed_out"

        # 4. JavaScript real execution
        js_res = client.post(f"/api/projects/{pid}/execute", headers=h_a, json={"entry_file": "app.js"})
        assert js_res.status_code == 200
        assert js_res.json()["status"] == "completed"
        assert "Hello from CodeSync" in js_res.json()["stdout"]

        # 5. SQL (SQLite) real execution
        sql_res = client.post(f"/api/projects/{pid}/execute", headers=h_a, json={"entry_file": "query.sql"})
        assert sql_res.status_code == 200
        assert sql_res.json()["status"] == "completed"
        assert "Hello from CodeSync" in sql_res.json()["stdout"]

        # 6. README.md must never execute
        doc_res = client.post(f"/api/projects/{pid}/execute", headers=h_a, json={"entry_file": "README.md"})
        assert doc_res.status_code == 200
        assert doc_res.json()["status"] == "blocked"

        # 7. Java: succeeds if JDK installed, or honestly reports runtime_missing
        jv_res = client.post(f"/api/projects/{pid}/execute", headers=h_a, json={"entry_file": "Main.java"})
        assert jv_res.status_code == 200
        assert jv_res.json()["status"] in ("completed", "runtime_missing")

        # 8. Controlled Web Preview serves HTML/CSS/JS and allows iframe embedding
        assert client.get(f"/api/projects/{pid}/preview/index.html").status_code == 401
        prev_html = client.get(f"/api/projects/{pid}/preview/index.html?token={tok_a}")
        assert prev_html.status_code == 200
        assert "Hello Preview" in prev_html.text
        assert prev_html.headers.get("x-frame-options") != "DENY"
        prev_css = client.get(f"/api/projects/{pid}/preview/styles.css", headers=h_a)
        assert prev_css.status_code == 200
        assert "#242821" in prev_css.text

        # 9. Multi-user isolation: outsider Account B cannot execute or preview (403)
        assert client.post(f"/api/projects/{pid}/execute", headers=h_b, json={"entry_file": "main.py"}).status_code == 403
        assert client.get(f"/api/projects/{pid}/preview/index.html?token={tok_b}").status_code == 403


def test_local_agent_pairing_auth_and_real_execution(tmp_path):
    agent_path = Path(__file__).resolve().parent.parent.parent / "local-agent" / "agent.py"
    spec = importlib.util.spec_from_file_location("codesync_local_agent", agent_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    state = mod.AgentState(tmp_path / "ws", mod.DEFAULT_ALLOWED_ORIGINS, pairing_code="CS-TEST99")
    server = ThreadingHTTPServer(("127.0.0.1", 0), mod.make_handler(state))
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    try:
        base = f"http://127.0.0.1:{port}"

        def _req(path, method="GET", body=None, headers=None):
            hdrs = dict(headers or {})
            data = None
            if body is not None:
                data = json.dumps(body).encode("utf-8")
                hdrs["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=hdrs, method=method)
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode("utf-8"))

        # Unauthenticated requests must be rejected (401)
        st_unauth, _ = _req("/runtimes")
        assert st_unauth == 401
        st_exec_unauth, _ = _req("/execute", method="POST", body={"command": "python -V"})
        assert st_exec_unauth == 401

        # Unauthorized Origin must be rejected (403)
        st_bad_origin, _ = _req("/pair", method="POST", body={"pairing_code": "CS-TEST99"}, headers={"Origin": "https://evil.example.com"})
        assert st_bad_origin == 403

        # Wrong pairing code rejected (403)
        st_bad_pair, _ = _req("/pair", method="POST", body={"pairing_code": "WRONG"})
        assert st_bad_pair == 403

        # Valid pairing returns Bearer token + real detected local runtimes
        st_pair, pair_data = _req("/pair", method="POST", body={"pairing_code": "CS-TEST99"}, headers={"Origin": "http://localhost:5173"})
        assert st_pair == 200
        assert pair_data["paired"] is True
        token = pair_data["token"]
        auth_h = {"Authorization": f"Bearer {token}", "Origin": "http://localhost:5173"}

        # Path traversal in /files/sync rejected (403)
        st_trav, _ = _req("/files/sync", method="POST", body={"files": [{"path": "../escape.py", "content": "x=1"}]}, headers=auth_h)
        assert st_trav == 403

        # Sync + execute real Python script locally
        st_sync, sync_data = _req("/files/sync", method="POST", body={"files": [{"path": "hello.py", "content": 'print("Hello from CodeSync")'}]}, headers=auth_h)
        assert st_sync == 200
        assert sync_data["synced_files"] == 1

        st_exec, exec_data = _req("/execute", method="POST", body={"command": "python hello.py"}, headers=auth_h)
        assert st_exec == 200
        assert exec_data["exit_code"] == 0
        assert "Hello from CodeSync" in exec_data["stdout"]
        assert exec_data["execution_mode"] == "local"
    finally:
        server.shutdown()
        server.server_close()
