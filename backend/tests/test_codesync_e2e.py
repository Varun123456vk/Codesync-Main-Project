"""
Comprehensive automated tests for CodeSync:
- Authentication & Authorization
- Project Management & Permissions
- Isolated Python Execution & Step Debugging
- Source-Revision Awareness (Continue vs Restart on latest revision)
- Real-Time WebSocket Sync
"""
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from starlette.testclient import TestClient

from app.main import app


async def _register_and_login(client: AsyncClient, prefix: str):
    uid = uuid.uuid4().hex[:8]
    email = f"{prefix}_{uid}@codesync.io"
    username = f"{prefix}_{uid}"
    password = "TestPassword123!"
    reg = await client.post(
        "/api/auth/register",
        json={"name": f"{prefix.title()} User", "email": email, "username": username, "password": password},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/auth/login",
        json={"username_or_email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"], reg.json()


@pytest.mark.asyncio
async def test_project_crud_and_permissions():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner_token, _ = await _register_and_login(client, "owner")
        viewer_token, viewer_user = await _register_and_login(client, "viewer")
        outsider_token, _ = await _register_and_login(client, "outsider")

        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
        outsider_headers = {"Authorization": f"Bearer {outsider_token}"}

        # 1. Create Project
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

        # 2. Duplicate name rejected
        dup = await client.post(
            "/api/projects",
            headers=owner_headers,
            json={"name": proj_name, "programming_language": "Python"},
        )
        assert dup.status_code == 400

        # 3. Outsider blocked from private project
        outsider_get = await client.get(f"/api/projects/{pid}", headers=outsider_headers)
        assert outsider_get.status_code == 403

        # 4. Change invited member to Viewer and confirm edit blocked
        mem_upd = await client.patch(
            f"/api/projects/{pid}/members/{viewer_user['id']}",
            headers=owner_headers,
            json={"role": "viewer"},
        )
        assert mem_upd.status_code == 200
        assert mem_upd.json()["role"] == "viewer"

        viewer_create_file = await client.post(
            f"/api/projects/{pid}/files",
            headers=viewer_headers,
            json={"path": "src/blocked.py", "content": "print(1)\n"},
        )
        assert viewer_create_file.status_code == 403

        # 5. Owner updates and deletes project
        patch_res = await client.patch(
            f"/api/projects/{pid}",
            headers=owner_headers,
            json={"description": "Updated description"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["description"] == "Updated description"

        del_res = await client.delete(f"/api/projects/{pid}", headers=owner_headers)
        assert del_res.status_code == 204


@pytest.mark.asyncio
async def test_isolated_execution_debugging_and_revision_divergence():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token, _ = await _register_and_login(client, "debugger")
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

        # Create clean Python file for debugging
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

        # 1. Isolated run
        run_res = await client.post(
            f"/api/projects/{pid}/run",
            headers=headers,
            json={"file_id": fid},
        )
        assert run_res.status_code == 200
        assert "TOTAL=60" in run_res.json()["stdout"]

        # 2. Start Debug Session with breakpoint at line 4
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

        # 3. Evaluate expression & step over
        eval_res = await client.post(
            f"/api/debug-sessions/{sid}/evaluate",
            headers=headers,
            json={"expression": "len(items)"},
        )
        assert eval_res.status_code == 200
        assert "=> 3" in eval_res.json()["output"]

        step_res = await client.post(f"/api/debug-sessions/{sid}/step-over", headers=headers)
        assert step_res.status_code == 200

        # 4. Modify shared file -> Revision diverges!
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

        # 5. Check revision divergence detection
        chk_res = await client.get(f"/api/debug-sessions/{sid}/revision-status", headers=headers)
        assert chk_res.status_code == 200
        chk = chk_res.json()
        assert chk["is_stale"] is True
        assert chk["session_revision"] == rev1
        assert chk["current_revision"] == rev2

        # 6. Check diff endpoint
        diff_res = await client.get(f"/api/projects/{pid}/files/{fid}/diff", headers=headers)
        assert diff_res.status_code == 200
        assert diff_res.json()["added_count"] >= 1
        assert diff_res.json()["removed_count"] >= 1

        # 7. Restart debug session -> picks up rev2!
        restart_res = await client.post(f"/api/debug-sessions/{sid}/restart", headers=headers)
        assert restart_res.status_code == 201 or restart_res.status_code == 200
        new_sess = restart_res.json()
        assert new_sess["source_revision"] == rev2
        assert new_sess["id"] != sid

        # Stop new session cleanly
        stop_res = await client.post(f"/api/debug-sessions/{new_sess['id']}/stop", headers=headers)
        assert stop_res.status_code == 200


def test_websocket_yjs_relay_two_clients():
    room = f"test_room_{uuid.uuid4().hex[:8]}"
    with TestClient(app) as client:
        with client.websocket_connect(f"/ws/yjs/{room}") as ws1:
            with client.websocket_connect(f"/ws/yjs/{room}") as ws2:
                # Yjs sync update frame (msg_type=0, subtype=2)
                sample_frame = bytes([0, 2, 1, 2, 3, 4])
                ws1.send_bytes(sample_frame)
                received = ws2.receive_bytes()
                assert received == sample_frame
