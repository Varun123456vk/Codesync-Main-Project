"""
Tests for CodeSync Google Gemini AI Development Agent integration.

Note: External Google Gemini API calls are mocked via `app.ai.gemini_client` /
`app.ai.planner` / `app.ai.agent` so tests run deterministically offline without
requiring a live `GEMINI_API_KEY`.
"""
import json
import time
import uuid
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.ai.agent import create_ai_task, get_ai_task
from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app
from app.services.collab_manager import collab_manager


def _setup_jwks(monkeypatch):
    issuer = "https://ai-test.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://ai-test.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1000)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "ai-key"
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
            "user_metadata": {"full_name": f"AI Dev {tag}"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "ai-key"},
    )
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    return token, headers, me.json()


def test_ai_status_never_leaks_api_key(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIzaFakeSecretShouldNeverLeak123")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")

    with TestClient(app) as client:
        _, headers, _ = _mint_user(client, pk, issuer, "status")
        res = client.get("/api/ai/status", headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert body["configured"] is True
        assert body["model"] == "gemini-2.5-flash"
        assert "AIzaFakeSecretShouldNeverLeak123" not in res.text


def test_gemini_missing_invalid_and_rate_limit_errors(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)

    with TestClient(app) as client:
        _, headers, _ = _mint_user(client, pk, issuer, "err")
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={"name": "AI Error Project", "description": "test"},
        )
        assert proj.status_code in (200, 201)
        project_id = proj.json()["id"]

        # 1. Missing API key -> 503 gemini_not_configured
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
        r1 = client.post(
            "/api/ai/plan",
            headers=headers,
            json={"project_id": project_id, "prompt": "Build a Python CLI"},
        )
        assert r1.status_code == 503
        assert r1.json()["detail"]["code"] == "gemini_not_configured"

        # 2. Invalid API key -> 401 gemini_auth_error
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "bad-key")

        class _InvalidKeyModels:
            def generate_content_stream(self, **kwargs):
                raise RuntimeError("401 API_KEY_INVALID: API key not valid")

        monkeypatch.setattr(
            "app.ai.gemini_client.build_gemini_client",
            lambda: SimpleNamespace(models=_InvalidKeyModels()),
        )
        r2 = client.post(
            "/api/ai/plan",
            headers=headers,
            json={"project_id": project_id, "prompt": "Build a Python CLI"},
        )
        assert r2.status_code == 401
        assert r2.json()["detail"]["code"] == "gemini_invalid_api_key"

        # 3. Rate limit -> 429 gemini_rate_limited
        class _RateLimitModels:
            def generate_content_stream(self, **kwargs):
                raise RuntimeError("429 RESOURCE_EXHAUSTED: Quota exceeded")

        monkeypatch.setattr(
            "app.ai.gemini_client.build_gemini_client",
            lambda: SimpleNamespace(models=_RateLimitModels()),
        )
        r3 = client.post(
            "/api/ai/plan",
            headers=headers,
            json={"project_id": project_id, "prompt": "Build a Python CLI"},
        )
        assert r3.status_code == 429
        assert r3.json()["detail"]["code"] == "gemini_rate_limited"


def test_ai_rbac_viewer_cannot_mutate_or_plan(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")

    with TestClient(app) as client:
        _, owner_headers, _ = _mint_user(client, pk, issuer, "owner")
        _, viewer_headers, viewer_me = _mint_user(client, pk, issuer, "viewer")

        proj = client.post(
            "/api/projects",
            headers=owner_headers,
            json={"name": "AI RBAC Project", "description": "rbac"},
        )
        assert proj.status_code in (200, 201)
        project_id = proj.json()["id"]

        inv = client.post(
            f"/api/projects/{project_id}/invitations",
            headers=owner_headers,
            json={"email": viewer_me["email"], "role": "viewer"},
        )
        assert inv.status_code in (200, 201)
        inv_id = inv.json()["id"]
        acc = client.post(f"/api/invitations/{inv_id}/accept", headers=viewer_headers)
        assert acc.status_code == 200

        # Viewer can read AI context
        ctx_res = client.get(f"/api/ai/context/{project_id}", headers=viewer_headers)
        assert ctx_res.status_code == 200

        # Viewer is forbidden from planning, generating, or approving
        assert (
            client.post(
                "/api/ai/plan",
                headers=viewer_headers,
                json={"project_id": project_id, "prompt": "Build app"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/ai/generate",
                headers=viewer_headers,
                json={"project_id": project_id, "prompt": "Build app"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/ai/approve",
                headers=viewer_headers,
                json={"project_id": project_id, "proposal_id": "abc12345", "decision": "approve"},
            ).status_code
            == 403
        )


def test_ai_autonomous_generation_yjs_sync_and_conflict_guard(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-key")

    async def _fake_stream_with_gemini(*, user_id, contents, system_instruction=None, cancel_event=None):
        yield {"type": "delta", "text": "## Requirements Analysis\nBuild hello.py.\n"}
        yield {"type": "usage", "usage": {"prompt_tokens": 10, "candidates_tokens": 12, "total_tokens": 22}}

    turn_counter = {"n": 0}

    async def _fake_generate_with_gemini(*, user_id, contents, system_instruction=None, tools=None, response_mime_type=None, cancel_event=None, max_retries=2):
        turn_counter["n"] += 1
        if turn_counter["n"] == 1:
            fc = SimpleNamespace(
                name="create_file",
                args={
                    "path": "src/hello.py",
                    "content": 'print("hello from gemini codesync")\n',
                    "summary": "Create hello entry point",
                },
            )
            return SimpleNamespace(function_calls=[fc], candidates=[]), {"prompt_tokens": 20, "candidates_tokens": 15, "total_tokens": 35}
        if turn_counter["n"] == 2:
            fc = SimpleNamespace(
                name="run_tests",
                args={"entry_file": "src/hello.py", "target_mode": "cloud"},
            )
            return SimpleNamespace(function_calls=[fc], candidates=[]), {"prompt_tokens": 15, "candidates_tokens": 10, "total_tokens": 25}
        return SimpleNamespace(function_calls=[], text="Created src/hello.py and verified execution.", candidates=[]), {"prompt_tokens": 10, "candidates_tokens": 8, "total_tokens": 18}

    monkeypatch.setattr("app.ai.planner.stream_with_gemini", _fake_stream_with_gemini)
    monkeypatch.setattr("app.ai.agent.generate_with_gemini", _fake_generate_with_gemini)

    with TestClient(app) as client:
        _, headers, _ = _mint_user(client, pk, issuer, "autogen")
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={"name": "AI Auto Project", "description": "yjs sync"},
        )
        assert proj.status_code in (200, 201)
        project_id = proj.json()["id"]

        gen = client.post(
            "/api/ai/generate",
            headers=headers,
            json={
                "project_id": project_id,
                "prompt": "Create a hello world python script and run it",
                "control_mode": "autonomous",
                "target_mode": "cloud",
                "include_plan": True,
            },
        )
        assert gen.status_code == 200
        body = gen.json()
        assert body["status"] == "completed"
        assert "src/hello.py" in body["changed_files"]
        assert body["usage"]["total_tokens"] == 22 + 35 + 25 + 18

        # Verify file persisted in DB & synced to Yjs CRDT room
        files = client.get(f"/api/projects/{project_id}/files", headers=headers).json()
        hello_file = next(f for f in files if f["path"] == "src/hello.py")
        assert hello_file["content"] == 'print("hello from gemini codesync")\n'
        room_id = f"{project_id}:{hello_file['id']}"
        assert collab_manager.doc_texts.get(room_id) == 'print("hello from gemini codesync")\n'
        assert len(collab_manager.doc_updates.get(room_id, [])) >= 1

        # Verify run_tests actually executed Python output
        test_tool = next(t for t in body["tool_history"] if t["tool"] == "run_tests")
        assert test_tool["result"]["status"] == "completed"
        assert "hello from gemini codesync" in test_tool["result"]["stdout"]

        # Verify concurrent collaborator edit is preserved when AI sends stale expected_hash
        upd = client.patch(
            f"/api/projects/{project_id}/files/{hello_file['id']}",
            headers=headers,
            json={"content": 'print("collaborator edit")\n'},
        )
        assert upd.status_code == 200

        stale_turn = {"done": False}

        async def _fake_stale_update(*, user_id, contents, system_instruction=None, tools=None, response_mime_type=None, cancel_event=None, max_retries=2):
            if not stale_turn["done"]:
                stale_turn["done"] = True
                fc = SimpleNamespace(
                    name="update_file",
                    args={
                        "path": "src/hello.py",
                        "content": 'print("ai overwrite")\n',
                        "expected_hash": "stale_hash_0000",
                    },
                )
                return SimpleNamespace(function_calls=[fc], candidates=[]), {"prompt_tokens": 5, "candidates_tokens": 5, "total_tokens": 10}
            return SimpleNamespace(function_calls=[], text="Conflict detected; collaborator edit preserved.", candidates=[]), {"prompt_tokens": 5, "candidates_tokens": 5, "total_tokens": 10}

        monkeypatch.setattr("app.ai.agent.generate_with_gemini", _fake_stale_update)
        cont = client.post(
            "/api/ai/continue",
            headers=headers,
            json={"project_id": project_id, "prompt": "Update hello.py"},
        )
        assert cont.status_code == 200
        conflict_res = next(t for t in cont.json()["tool_history"] if t["tool"] == "update_file")
        assert conflict_res["result"].get("conflict") is True

        refreshed = client.get(f"/api/projects/{project_id}/files/{hello_file['id']}", headers=headers).json()
        assert refreshed["content"] == 'print("collaborator edit")\n'


def test_ai_interactive_mode_proposal_and_approval(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-key")

    async def _fake_interactive(*, user_id, contents, system_instruction=None, tools=None, response_mime_type=None, cancel_event=None, max_retries=2):
        fc = SimpleNamespace(
            name="create_file",
            args={"path": "notes.txt", "content": "Interactive draft", "summary": "Propose notes.txt"},
        )
        return SimpleNamespace(function_calls=[fc], candidates=[]), {"prompt_tokens": 10, "candidates_tokens": 10, "total_tokens": 20}

    monkeypatch.setattr("app.ai.agent.generate_with_gemini", _fake_interactive)

    with TestClient(app) as client:
        _, headers, _ = _mint_user(client, pk, issuer, "interactive")
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={"name": "AI Interactive Project", "description": "approval"},
        )
        project_id = proj.json()["id"]

        gen = client.post(
            "/api/ai/generate",
            headers=headers,
            json={
                "project_id": project_id,
                "prompt": "Create notes.txt",
                "control_mode": "interactive",
                "include_plan": False,
            },
        )
        assert gen.status_code == 200
        data = gen.json()
        assert data["status"] == "awaiting_approval"
        assert len(data["pending_proposals"]) == 1
        proposal_id = data["pending_proposals"][0]["proposal_id"]

        # File must NOT exist yet before approval
        files_before = client.get(f"/api/projects/{project_id}/files", headers=headers).json()
        assert not any(f["path"] == "notes.txt" for f in files_before)

        # Approve proposal
        app_res = client.post(
            "/api/ai/approve",
            headers=headers,
            json={"project_id": project_id, "proposal_id": proposal_id, "decision": "approve"},
        )
        assert app_res.status_code == 200
        assert app_res.json().get("action") == "created"

        files_after = client.get(f"/api/projects/{project_id}/files", headers=headers).json()
        notes = next(f for f in files_after if f["path"] == "notes.txt")
        assert notes["content"] == "Interactive draft"


def test_ai_task_cancellation_stop(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)

    with TestClient(app) as client:
        _, headers, me = _mint_user(client, pk, issuer, "stop")
        task = create_ai_task(project_id=str(uuid.uuid4()), user_id=str(me["id"]))
        res = client.post("/api/ai/stop", headers=headers, json={"task_id": task.task_id})
        assert res.status_code == 200
        assert res.json()["status"] == "cancelled"
        assert get_ai_task(task.task_id).cancel_event.is_set() is True


def test_ai_upgraded_chat_context_tools_terminal_pause_and_revert(monkeypatch):
    from types import SimpleNamespace
    from app.ai.project_context import (
        analyze_project_architecture,
        is_excluded_ai_path,
        redact_secrets_for_ai,
    )

    pk, issuer = _setup_jwks(monkeypatch)

    # 1. Context engine excludes secrets/vendor dirs and redacts inline secrets
    assert is_excluded_ai_path(".env") is True
    assert is_excluded_ai_path("node_modules/react/index.js") is True
    assert is_excluded_ai_path(".env.example") is False
    assert "[REDACTED]" in redact_secrets_for_ai("GEMINI_API_KEY='AIzaSy1234567890'")
    arch = analyze_project_architecture(
        [{"path": "package.json", "file_type": "text"}, {"path": "src/App.tsx", "file_type": "text"}],
        {"package.json": '{"dependencies":{"react":"19.0.0"}}', "src/App.tsx": "export function App() { return null; }"},
    )
    assert "React" in arch["frameworks"]

    with TestClient(app) as client:
        _, headers, me = _mint_user(client, pk, issuer, "upgraded")
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={"name": f"AiUpgrade_{uuid.uuid4().hex[:6]}", "programming_language": "Python"},
        ).json()
        pid = proj["id"]

        # Create initial file and .env (which AI must never read)
        client.post(f"/api/projects/{pid}/files", headers=headers, json={"path": "app.py", "content": "def greet():\n    return 'v1'\n"})
        client.post(f"/api/projects/{pid}/files", headers=headers, json={"path": ".env", "content": "SECRET_KEY=supersecret"})

        # 2. Chat Mode (read-only)
        async def _fake_chat(*args, **kwargs):
            return SimpleNamespace(text="greet() returns 'v1'."), {"prompt_tokens": 5, "candidates_tokens": 5, "total_tokens": 10}

        monkeypatch.setattr("app.ai.agent.generate_with_gemini", _fake_chat)
        chat_res = client.post(
            "/api/ai/chat",
            headers=headers,
            json={"project_id": pid, "prompt": "What does greet() return?", "attached_files": ["app.py"]},
        )
        assert chat_res.status_code == 200
        assert "v1" in chat_res.json()["answer"]

        # 3. Pause & Resume task lifecycle
        task = create_ai_task(project_id=pid, user_id=str(me["id"]))
        task.status = "running"
        p_res = client.post("/api/ai/pause", headers=headers, json={"task_id": task.task_id})
        assert p_res.status_code == 200 and p_res.json()["status"] == "paused"
        assert task.pause_event.is_set() is False
        r_res = client.post("/api/ai/resume", headers=headers, json={"task_id": task.task_id})
        assert r_res.status_code == 200 and r_res.json()["status"] == "running"
        assert task.pause_event.is_set() is True

        # 4. Agent Mode: apply_patch, run_command (safe + approval-gated pip install), git block
        calls = [
            SimpleNamespace(
                function_calls=[
                    SimpleNamespace(name="read_file", args={"path": ".env"}),
                    SimpleNamespace(
                        name="apply_patch",
                        args={"path": "app.py", "search_block": "return 'v1'", "replace_block": "return 'v2'", "summary": "Bump to v2"},
                    ),
                    SimpleNamespace(name="run_command", args={"command": "python -c \"print('CMD_OK')\""}),
                    SimpleNamespace(name="run_command", args={"command": "git push origin main"}),
                    SimpleNamespace(name="run_command", args={"command": "pip install requests"}),
                ],
                text="",
                candidates=[],
            ),
            SimpleNamespace(function_calls=[], text="Patched app.py and ran verification.", candidates=[]),
        ]

        async def _fake_agent(*args, **kwargs):
            return calls.pop(0), {"prompt_tokens": 10, "candidates_tokens": 10, "total_tokens": 20}

        monkeypatch.setattr("app.ai.agent.generate_with_gemini", _fake_agent)
        gen_res = client.post(
            "/api/ai/generate",
            headers=headers,
            json={"project_id": pid, "prompt": "Upgrade app.py to v2", "include_plan": False},
        )
        assert gen_res.status_code == 200, gen_res.text
        data = gen_res.json()
        history = data["tool_history"]
        # .env blocked
        assert history[0]["result"]["ok"] is False
        # apply_patch succeeded
        assert history[1]["result"]["ok"] is True
        # safe command executed
        assert history[2]["result"]["ok"] is True and "CMD_OK" in history[2]["result"]["stdout"]
        # git blocked in AI tools
        assert history[3]["result"]["ok"] is False
        # pip install gated behind approval
        assert history[4]["result"]["status"] == "awaiting_approval"

        # 5. Context includes file_changes & terminal_logs; Revert restores v1
        ctx_res = client.get(f"/api/ai/context/{pid}", headers=headers).json()
        assert len(ctx_res["file_changes"]) >= 1
        assert len(ctx_res["terminal_logs"]) >= 1
        change_id = ctx_res["file_changes"][-1]["change_id"]
        rev_res = client.post("/api/ai/revert", headers=headers, json={"project_id": pid, "change_id": change_id})
        assert rev_res.status_code == 200 and rev_res.json()["ok"] is True
        files_after = client.get(f"/api/projects/{pid}/files", headers=headers).json()
        app_py = next(f for f in files_after if f["path"] == "app.py")
        assert "return 'v1'" in app_py["content"]
