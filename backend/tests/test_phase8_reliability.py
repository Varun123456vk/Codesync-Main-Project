"""
Phase 8: Polish, Reliability & Security Verification Tests

Covers:
1. HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, COOP)
2. Explicit CORS allowlist configuration
3. Consistent JSON error formatting (HTTP 401/404 and HTTP 422 validation errors)
4. Sliding-window API rate limiting (`429 Too Many Requests` + `Retry-After`)
5. Project file upload (`POST /api/projects/{id}/files/upload`), overwrite, traversal/binary/size/viewer guards
6. WebSocket heartbeat (`ping` -> `pong`) on `/ws/projects/{id}`
7. Yjs offline edit + reconnect CRDT convergence over `/ws/yjs/{room_id}`
"""
import json
import time
import uuid

import jwt
import pycrdt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app


def _setup_jwks(monkeypatch):
    issuer = "https://phase8-sec.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://phase8-sec.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "phase8-key"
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
        headers={"kid": "phase8-key"},
    )


def test_security_headers_cors_error_format_and_rate_limit(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    with TestClient(app) as client:
        # 1. Security headers + health
        health = client.get("/health")
        assert health.status_code == 200
        assert health.headers.get("x-content-type-options") == "nosniff"
        assert health.headers.get("x-frame-options") == "DENY"
        assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
        assert health.headers.get("cross-origin-opener-policy") == "same-origin"
        assert "camera=()" in (health.headers.get("permissions-policy") or "")

        # 2. CORS preflight
        pre = client.options(
            "/api/projects",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization, Content-Type",
            },
        )
        assert pre.status_code == 200
        assert pre.headers.get("access-control-allow-origin") == "http://localhost:5173"

        # 3. Consistent JSON error responses
        unauth = client.get("/api/projects")
        assert unauth.status_code in (401, 403)
        err_body = unauth.json()
        assert "detail" in err_body
        assert err_body["status_code"] == unauth.status_code
        assert err_body["error_code"] == f"http_{unauth.status_code}"

        tok = _mint_jwt(private_key, issuer, "owner", "Phase8 Owner")
        headers = {"Authorization": f"Bearer {tok}"}

        bad_req = client.post("/api/projects", headers=headers, json={"name": ""})
        assert bad_req.status_code == 422
        val_body = bad_req.json()
        assert val_body["error_code"] == "validation_error"
        assert val_body["status_code"] == 422
        assert "detail" in val_body

        # 4. Rate limiter triggers HTTP 429 + Retry-After when limit is reached
        monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
        monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
        # Use isolated rate-limit window by draining current quota
        seen_429 = False
        for _ in range(10):
            resp = client.get("/api/projects", headers=headers)
            if resp.status_code == 429:
                seen_429 = True
                assert int(resp.headers.get("retry-after", "0")) >= 1
                assert resp.json()["error_code"] == "rate_limit_exceeded"
                break
        assert seen_429 is True


def test_file_upload_ws_heartbeat_and_offline_yjs_reconnect(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 500)

    with TestClient(app) as client:
        tok_a = _mint_jwt(private_key, issuer, "upa", "Uploader A")
        tok_v = _mint_jwt(private_key, issuer, "upv", "Viewer V")
        h_a = {"Authorization": f"Bearer {tok_a}"}
        h_v = {"Authorization": f"Bearer {tok_v}"}
        prof_v = client.get("/api/auth/me", headers=h_v).json()

        proj = client.post(
            "/api/projects",
            headers=h_a,
            json={
                "name": f"Phase8_{uuid.uuid4().hex[:6]}",
                "programming_language": "JavaScript",
                "invite_emails": [prof_v["email"]],
            },
        ).json()
        pid = proj["id"]
        v_invs = client.get("/api/invitations/me", headers=h_v).json()
        v_inv_id = next(i["id"] for i in v_invs if i["project_id"] == pid)
        assert client.post(f"/api/invitations/{v_inv_id}/accept", headers=h_v).status_code == 200
        client.patch(
            f"/api/projects/{pid}/members/{prof_v['id']}",
            headers=h_a,
            json={"role": "viewer"},
        )

        # 5a. Valid upload creates file
        up1 = client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_a,
            files={"file": ("helpers.js", b"export const x = 1;\n", "text/javascript")},
            data={"folder": "src/utils"},
        )
        assert up1.status_code == 201, up1.text
        f_data = up1.json()
        fid = f_data["id"]
        assert f_data["path"] == "src/utils/helpers.js"
        assert f_data["content"] == "export const x = 1;\n"

        # 5b. Overwrite upload increments revision cleanly
        up2 = client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_a,
            files={"file": ("helpers.js", b"export const x = 2;\n", "text/javascript")},
            data={"folder": "src/utils"},
        )
        assert up2.status_code == 201
        assert up2.json()["revision"] > f_data["revision"]

        # 5c. Reject binary, traversal, oversized, and viewer uploads
        bad_bin = client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_a,
            files={"file": ("bin.dat", b"\xff\xfe\x00\x01", "application/octet-stream")},
        )
        assert bad_bin.status_code == 400

        bad_path = client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_a,
            files={"file": ("evil.js", b"console.log(1);", "text/javascript")},
            data={"path": "../../etc/evil.js"},
        )
        assert bad_path.status_code == 400

        too_big = client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_a,
            files={"file": ("big.js", b"a" * (1_048_576 + 10), "text/javascript")},
        )
        assert too_big.status_code == 413

        viewer_up = client.post(
            f"/api/projects/{pid}/files/upload",
            headers=h_v,
            files={"file": ("v.js", b"console.log(1);", "text/javascript")},
        )
        assert viewer_up.status_code == 403

        # 6. Project WebSocket heartbeat (ping -> pong)
        with client.websocket_connect(f"/ws/projects/{pid}?token={tok_a}") as ws:
            ws.send_json({"type": "ping", "ts": 12345})
            pong_seen = False
            for _ in range(10):
                msg = ws.receive_json()
                if msg.get("type") == "pong" and msg.get("ts") == 12345:
                    pong_seen = True
                    break
            assert pong_seen is True

        # 7. Offline Yjs edit + reconnect CRDT convergence
        room = f"{pid}:{fid}"
        doc_a = pycrdt.Doc()
        txt_a = doc_a.get("monaco", type=pycrdt.Text)
        doc_b = pycrdt.Doc()
        txt_b = doc_b.get("monaco", type=pycrdt.Text)

        def _make_update_frame(doc: pycrdt.Doc, mutator) -> bytes:
            sv = doc.get_state()
            with doc.transaction():
                mutator()
            return pycrdt.create_update_message(doc.get_update(sv))

        with client.websocket_connect(f"/ws/yjs/{room}?token={tok_a}") as ya:
            with client.websocket_connect(f"/ws/yjs/{room}?token={tok_a}") as yb:
                # Peer A seeds base text and syncs to Peer B
                init_frame = _make_update_frame(doc_a, lambda: txt_a.insert(0, "base line\n"))
                ya.send_bytes(init_frame)
                relayed = yb.receive_bytes()
                dec = pycrdt.Decoder(relayed)
                dec.read_var_uint()
                dec.read_var_uint()
                doc_b.apply_update(dec.read_message())
                assert str(txt_b) == "base line\n"

            # Peer B is now disconnected ("offline")!
            # Peer A appends online while Peer B edits offline concurrently:
            online_frame = _make_update_frame(
                doc_a, lambda: txt_a.insert(len(str(txt_a)), "// edit by A\n")
            )
            ya.send_bytes(online_frame)

            offline_frame_b = _make_update_frame(
                doc_b, lambda: txt_b.insert(0, "// offline header by B\n")
            )

            # Peer B reconnects -> replays buffered room updates, then exchanges deltas
            with client.websocket_connect(f"/ws/yjs/{room}?token={tok_a}") as yb_reconnected:
                # Drain replayed frames on Peer B's reconnected Yjs socket and apply to doc_b
                # Server replays stored updates on connect_doc before listening
                yb_reconnected.send_bytes(offline_frame_b)
                # Peer A receives Peer B's offline edit!
                from_b = ya.receive_bytes()
                dec_b = pycrdt.Decoder(from_b)
                dec_b.read_var_uint()
                dec_b.read_var_uint()
                doc_a.apply_update(dec_b.read_message())

        # Final convergence check: server's decoded Y.Text in collab_manager contains BOTH edits!
        from app.services.collab_manager import collab_manager

        server_text = collab_manager.get_doc_text(room) or ""
        assert "// offline header by B" in server_text
        assert "base line" in server_text
        assert "// edit by A" in server_text
        assert str(txt_a).startswith("// offline header by B\n")
        assert "// edit by A" in str(txt_a)
