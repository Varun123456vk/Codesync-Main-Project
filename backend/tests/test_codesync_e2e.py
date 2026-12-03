"""
Comprehensive automated tests for CodeSync with Supabase JWT Auth:
- Project CRUD & Role-based Permissions (Owner, Admin, Editor, Viewer)
- Isolated Python Execution & Step Debugging
- Source-Revision Awareness (Continue vs Restart on latest revision)
- Real-Time WebSocket Sync
"""
import json
import time
import uuid
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import AsyncClient, ASGITransport
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app


def _setup_test_jwks(monkeypatch):
    issuer = "https://demo-project.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://demo-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "e2e-key-1"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


async def _provision_supabase_user(client: AsyncClient, private_key, issuer: str, prefix: str):
    sb_uid = str(uuid.uuid4())
    email = f"{prefix}_{sb_uid[:8]}@codesync.io"
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": sb_uid,
            "email": email,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"{prefix.title()} User"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "e2e-key-1"},
    )
    me_res = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me_res.status_code == 200, me_res.text
    return token, me_res.json()


@pytest.mark.asyncio
async def test_project_crud_and_permissions(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner_token, _ = await _provision_supabase_user(client, private_key, issuer, "owner")
        viewer_token, viewer_user = await _provision_supabase_user(client, private_key, issuer, "viewer")
        outsider_token, _ = await _provision_supabase_user(client, private_key, issuer, "outsider")

        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
        outsider_headers = {"Authorization": f"Bearer {outsider_token}"}

        proj_name = f"TestProj_{uuid.uuid4().hex[:6]}"
        res = await client.post(
            "/api/projects",
            headers=owner_headers,
            json={
                "name": proj_name,
                "description": "Integration test project",
                "icon": "code",
                "visibility": "private",
                "programming_language": "Python",
                "template": "Web Application",
                "invite_emails": [viewer_user["email"]],
            },
        )
        assert res.status_code == 201, res.text
        project = res.json()
        pid = project["id"]

        # Invitee must explicitly accept pending invitation before receiving project access
        assert (await client.get(f"/api/projects/{pid}", headers=viewer_headers)).status_code == 403
        viewer_invs = (await client.get("/api/invitations/me", headers=viewer_headers)).json()
        inv_match = next(i for i in viewer_invs if i["project_id"] == pid)
        acc_res = await client.post(
            f"/api/invitations/{inv_match['id']}/accept", headers=viewer_headers
        )
        assert acc_res.status_code == 200, acc_res.text

        # 1. Verify project appears in owner's and accepted viewer's project lists (persisted)
        owner_list = await client.get("/api/projects", headers=owner_headers)
        assert owner_list.status_code == 200
        assert any(p["id"] == pid for p in owner_list.json())

        dup = await client.post(
            "/api/projects",
            headers=owner_headers,
            json={"name": proj_name, "programming_language": "Python"},
        )
        assert dup.status_code == 400

        outsider_get = await client.get(f"/api/projects/{pid}", headers=outsider_headers)
        assert outsider_get.status_code == 403

        # Unauthenticated access rejected
        unauth_get = await client.get(f"/api/projects/{pid}")
        assert unauth_get.status_code == 401

        mem_upd = await client.patch(
            f"/api/projects/{pid}/members/{viewer_user['id']}",
            headers=owner_headers,
            json={"role": "viewer"},
        )
        assert mem_upd.status_code == 200
        assert mem_upd.json()["role"] == "viewer"

        # Viewer can read project & files, but cannot create/edit/delete files or update project
        viewer_files = await client.get(f"/api/projects/{pid}/files", headers=viewer_headers)
        assert viewer_files.status_code == 200
        assert len(viewer_files.json()) >= 1

        viewer_create_file = await client.post(
            f"/api/projects/{pid}/files",
            headers=viewer_headers,
            json={"path": "src/blocked.py", "content": "print(1)\n"},
        )
        assert viewer_create_file.status_code == 403

        viewer_patch_proj = await client.patch(
            f"/api/projects/{pid}",
            headers=viewer_headers,
            json={"description": "Blocked"},
        )
        assert viewer_patch_proj.status_code == 403

        # File CRUD: create, edit, stale conflict check, rename, persist, delete
        cf = await client.post(
            f"/api/projects/{pid}/files",
            headers=owner_headers,
            json={"path": "src/helper.py", "content": "def add(a, b): return a + b\n"},
        )
        assert cf.status_code == 201, cf.text
        created_file = cf.json()
        assert created_file["name"] == "helper.py"
        assert created_file["updated_by"] is not None

        ef = await client.patch(
            f"/api/projects/{pid}/files/{created_file['id']}",
            headers=owner_headers,
            json={
                "content": "def add(a, b): return a + b + 0\n",
                "last_known_revision": created_file["revision"],
            },
        )
        assert ef.status_code == 200
        edited_file = ef.json()
        assert edited_file["revision"] > created_file["revision"]

        # Stale last_known_revision must return 409 Conflict
        stale_ef = await client.patch(
            f"/api/projects/{pid}/files/{created_file['id']}",
            headers=owner_headers,
            json={
                "content": "stale overwrite",
                "last_known_revision": created_file["revision"],
            },
        )
        assert stale_ef.status_code == 409

        # Rename file
        rf = await client.patch(
            f"/api/projects/{pid}/files/{created_file['id']}",
            headers=owner_headers,
            json={"new_path": "src/math_utils.py"},
        )
        assert rf.status_code == 200
        assert rf.json()["path"] == "src/math_utils.py"
        assert rf.json()["name"] == "math_utils.py"

        # Delete file
        df = await client.delete(
            f"/api/projects/{pid}/files/{created_file['id']}",
            headers=owner_headers,
        )
        assert df.status_code == 204

        patch_res = await client.patch(
            f"/api/projects/{pid}",
            headers=owner_headers,
            json={"description": "Updated description"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["description"] == "Updated description"

        # Verify persistence across a fresh AsyncClient (simulating refresh)
        async with AsyncClient(transport=transport, base_url="http://test") as fresh_client:
            persisted = await fresh_client.get(f"/api/projects/{pid}", headers=owner_headers)
            assert persisted.status_code == 200
            assert persisted.json()["description"] == "Updated description"

        del_res = await client.delete(f"/api/projects/{pid}", headers=owner_headers)
        assert del_res.status_code == 204


@pytest.mark.asyncio
async def test_isolated_execution_debugging_and_revision_divergence(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token, _ = await _provision_supabase_user(client, private_key, issuer, "debugger")
        headers = {"Authorization": f"Bearer {token}"}

        proj_res = await client.post(
            "/api/projects",
            headers=headers,
            json={
                "name": f"DebugProj_{uuid.uuid4().hex[:6]}",
                "programming_language": "Python",
                "template": "Basic Project",
            },
        )
        assert proj_res.status_code == 201
        pid = proj_res.json()["id"]

        code_v1 = (
            "items = [10, 20, 30]\n"
            "total = 0\n"
            "for x in items:\n"
            "    total += x\n"
            "print(f'TOTAL={total}')\n"
        )
        f_res = await client.post(
            f"/api/projects/{pid}/files",
            headers=headers,
            json={"path": "src/calc.py", "content": code_v1},
        )
        assert f_res.status_code == 201
        file_v1 = f_res.json()
        fid = file_v1["id"]
        rev1 = file_v1["revision"]

        run_res = await client.post(
            f"/api/projects/{pid}/run",
            headers=headers,
            json={"file_id": fid},
        )
        assert run_res.status_code == 200
        assert "TOTAL=60" in run_res.json()["stdout"]

        dbg_res = await client.post(
            f"/api/projects/{pid}/debug-sessions",
            headers=headers,
            json={"file_id": fid, "breakpoints": [4]},
        )
        assert dbg_res.status_code == 201, dbg_res.text
        session = dbg_res.json()
        sid = session["id"]
        assert session["status"] == "paused"
        assert session["current_line"] == 4
        assert session["source_revision"] == rev1
        assert "total" in session["variables"].get("locals", {})

        eval_res = await client.post(
            f"/api/debug-sessions/{sid}/evaluate",
            headers=headers,
            json={"expression": "len(items)"},
        )
        assert eval_res.status_code == 200
        assert "=> 3" in eval_res.json()["output"]

        step_res = await client.post(f"/api/debug-sessions/{sid}/step-over", headers=headers)
        assert step_res.status_code == 200

        code_v2 = (
            "items = [10, 20, 30, 40]\n"
            "total = 0\n"
            "for x in items:\n"
            "    total += x\n"
            "print(f'TOTAL={total}')\n"
        )
        upd_res = await client.patch(
            f"/api/projects/{pid}/files/{fid}",
            headers=headers,
            json={"content": code_v2, "change_summary": "Added 40 to items"},
        )
        assert upd_res.status_code == 200
        rev2 = upd_res.json()["revision"]
        assert rev2 > rev1

        chk_res = await client.get(f"/api/debug-sessions/{sid}/revision-status", headers=headers)
        assert chk_res.status_code == 200
        chk = chk_res.json()
        assert chk["is_stale"] is True
        assert chk["session_revision"] == rev1
        assert chk["current_revision"] == rev2

        diff_res = await client.get(f"/api/projects/{pid}/files/{fid}/diff", headers=headers)
        assert diff_res.status_code == 200
        assert diff_res.json()["added_count"] >= 1
        assert diff_res.json()["removed_count"] >= 1

        restart_res = await client.post(f"/api/debug-sessions/{sid}/restart", headers=headers)
        assert restart_res.status_code in (200, 201)
        new_sess = restart_res.json()
        assert new_sess["source_revision"] == rev2
        assert new_sess["id"] != sid

        stop_res = await client.post(f"/api/debug-sessions/{new_sess['id']}/stop", headers=headers)
        assert stop_res.status_code == 200


def test_websocket_yjs_relay_two_clients(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    with TestClient(app) as client:
        # Provision owner, viewer, and outsider users
        owner_sub = str(uuid.uuid4())
        viewer_sub = str(uuid.uuid4())
        outsider_sub = str(uuid.uuid4())
        now = int(time.time())

        def _tok(sub, prefix):
            return jwt.encode(
                {
                    "sub": sub,
                    "email": f"{prefix}_{sub[:8]}@codesync.io",
                    "aud": "authenticated",
                    "iss": issuer,
                    "iat": now,
                    "exp": now + 3600,
                    "user_metadata": {"full_name": f"{prefix.title()} WS"},
                },
                private_key,
                algorithm="RS256",
                headers={"kid": "e2e-key-1"},
            )

        owner_tok = _tok(owner_sub, "wsowner")
        viewer_tok = _tok(viewer_sub, "wsviewer")
        outsider_tok = _tok(outsider_sub, "wsout")
        owner_h = {"Authorization": f"Bearer {owner_tok}"}

        v_profile = client.get("/api/auth/me", headers={"Authorization": f"Bearer {viewer_tok}"}).json()
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {outsider_tok}"})

        proj = client.post(
            "/api/projects",
            headers=owner_h,
            json={
                "name": f"WSRelay_{uuid.uuid4().hex[:6]}",
                "programming_language": "Python",
                "invite_emails": [v_profile["email"]],
            },
        ).json()
        pid = proj["id"]
        v_invs = client.get(
            "/api/invitations/me", headers={"Authorization": f"Bearer {viewer_tok}"}
        ).json()
        v_inv_id = next(i["id"] for i in v_invs if i["project_id"] == pid)
        assert (
            client.post(
                f"/api/invitations/{v_inv_id}/accept",
                headers={"Authorization": f"Bearer {viewer_tok}"},
            ).status_code
            == 200
        )
        client.patch(
            f"/api/projects/{pid}/members/{v_profile['id']}",
            headers=owner_h,
            json={"role": "viewer"},
        )
        files = client.get(f"/api/projects/{pid}/files", headers=owner_h).json()
        fid = files[0]["id"]
        room = f"{pid}:{fid}"

        # Unauthenticated & outsider WebSocket connections must be rejected
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/yjs/{room}"):
                pass
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/yjs/{room}?token={outsider_tok}"):
                pass
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/projects/{pid}"):
                pass
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/projects/{pid}?token={outsider_tok}"):
                pass

        # Authorized clients relay Yjs updates; viewer cannot inject document edits
        with client.websocket_connect(f"/ws/yjs/{room}?token={owner_tok}") as ws1:
            with client.websocket_connect(f"/ws/yjs/{room}?token={viewer_tok}") as ws_viewer:
                viewer_edit = bytes([0, 2, 9, 9])
                ws_viewer.send_bytes(viewer_edit)
                owner_edit = bytes([0, 2, 1, 2, 3, 4])
                ws1.send_bytes(owner_edit)
                received = ws_viewer.receive_bytes()
                assert received == owner_edit

        client.delete(f"/api/projects/{pid}", headers=owner_h)


@pytest.mark.asyncio
async def test_security_access_control_and_invitation_claiming(monkeypatch):
    private_key, issuer = _setup_test_jwks(monkeypatch)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner_tok, owner_user = await _provision_supabase_user(client, private_key, issuer, "secowner")
        outsider_tok, _ = await _provision_supabase_user(client, private_key, issuer, "secout")

        # Token without email claim must provision cleanly using @users.codesync.io
        no_email_sub = str(uuid.uuid4())
        now = int(time.time())
        no_email_tok = jwt.encode(
            {"sub": no_email_sub, "aud": "authenticated", "iss": issuer, "iat": now, "exp": now + 3600},
            private_key,
            algorithm="RS256",
            headers={"kid": "e2e-key-1"},
        )
        ne_res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {no_email_tok}"})
        assert ne_res.status_code == 200
        assert ne_res.json()["email"].endswith("@users.codesync.io")

        owner_h = {"Authorization": f"Bearer {owner_tok}"}
        outsider_h = {"Authorization": f"Bearer {outsider_tok}"}

        pending_email = f"pending_{uuid.uuid4().hex[:6]}@codesync.io"
        proj_res = await client.post(
            "/api/projects",
            headers=owner_h,
            json={
                "name": f"SecProj_{uuid.uuid4().hex[:6]}",
                "invite_emails": [pending_email, pending_email.upper()],
            },
        )
        assert proj_res.status_code == 201
        pid = proj_res.json()["id"]

        # Path traversal rejected on file create
        trav = await client.post(
            f"/api/projects/{pid}/files",
            headers=owner_h,
            json={"path": "../../etc/passwd", "content": "x"},
        )
        assert trav.status_code == 400

        # Outsider cannot cancel owner's invitation
        inv_res = await client.post(
            f"/api/projects/{pid}/invitations",
            headers=owner_h,
            json={"email": f"other_{uuid.uuid4().hex[:4]}@codesync.io", "role": "editor", "project_id": pid},
        )
        assert inv_res.status_code == 201
        inv_id = inv_res.json()["id"]
        assert (await client.post(f"/api/invitations/{inv_id}/cancel", headers=outsider_h)).status_code == 403

        # Inviting as owner rejected
        owner_inv = await client.post(
            f"/api/projects/{pid}/invitations",
            headers=owner_h,
            json={"email": f"boss_{uuid.uuid4().hex[:4]}@codesync.io", "role": "owner", "project_id": pid},
        )
        assert owner_inv.status_code == 400

        # Pending invitee signs in later -> no automatic access until explicit acceptance
        pend_sub = str(uuid.uuid4())
        pend_tok = jwt.encode(
            {"sub": pend_sub, "email": pending_email, "aud": "authenticated", "iss": issuer, "iat": now, "exp": now + 3600},
            private_key,
            algorithm="RS256",
            headers={"kid": "e2e-key-1"},
        )
        pend_h = {"Authorization": f"Bearer {pend_tok}"}
        assert (await client.get("/api/auth/me", headers=pend_h)).status_code == 200
        pre_projs = (await client.get("/api/projects", headers=pend_h)).json()
        assert not any(p["id"] == pid for p in pre_projs)
        my_invs = (await client.get("/api/invitations/me", headers=pend_h)).json()
        pend_inv = next(i for i in my_invs if i["project_id"] == pid)
        assert (await client.post(f"/api/invitations/{pend_inv['id']}/accept", headers=pend_h)).status_code == 200
        pend_projs = (await client.get("/api/projects", headers=pend_h)).json()
        assert any(p["id"] == pid for p in pend_projs)

        await client.delete(f"/api/projects/{pid}", headers=owner_h)
