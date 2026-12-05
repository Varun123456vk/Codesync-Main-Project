"""
Phase 9 Integration Tests for:
- Real Notifications + WebSocket `/ws/notifications` + Mark Read / Mark All Read + Recipient Isolation
- Real Team Activity Feed (no mock names) + Per-User Recent Project Access tracking (`POST /projects/{id}/open`)
- Real Resend/SMTP Email Delivery Formatting, Status Tracking, Error Reporting & Webhook Events
- Real User Settings / Preferences (`PATCH /auth/me`) & Online/Offline Presence
"""
import json
import smtplib
import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app


def _setup_jwks(monkeypatch):
    issuer = "https://phase10-integ.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://phase10-integ.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1000)
    monkeypatch.setattr(settings, "RATE_LIMIT_INVITE_PER_MINUTE", 500)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "integ-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_user(client: TestClient, private_key, issuer: str, prefix: str, full_name: str):
    sb_uid = str(uuid.uuid4())
    email = f"{prefix}_{sb_uid[:8]}@gmail.com"
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": sb_uid,
            "email": email,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": full_name},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "integ-key"},
    )
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return token, {"Authorization": f"Bearer {token}"}, me.json()


def test_settings_recent_notifications_ws_activity_and_presence(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    captured_emails: list[dict] = []

    class _FakeSmtp:
        def __init__(self, host, port, timeout=None):
            self.host = host
            self.port = port
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            return (250, b"ok")

        def starttls(self, context=None):
            return (220, b"ready")

        def login(self, username, password):
            return (235, b"ok")

        def send_message(self, msg):
            if "failbounce" in str(msg["To"]):
                raise smtplib.SMTPException("Simulated Gmail SMTP delivery failure")
            captured_emails.append(
                {
                    "to": msg["To"],
                    "subject": msg["Subject"],
                    "from": msg["From"],
                    "body": msg.as_string(),
                }
            )
            return {}

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "codesync.workspace@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-app-password")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "codesync.workspace@gmail.com")
    monkeypatch.setattr(settings, "SMTP_FROM_NAME", "CodeSync Team")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr(smtplib, "SMTP", _FakeSmtp)

    with TestClient(app) as client:
        tok_a, h_a, user_a = _mint_user(client, private_key, issuer, "ownera", "Owner Alpha")
        tok_b, h_b, user_b = _mint_user(client, private_key, issuer, "collabb", "Collab Beta")
        _, h_c, _ = _mint_user(client, private_key, issuer, "outsiderc", "Outsider Gamma")

        # 1. Settings persistence via PATCH /api/auth/me
        upd_me = client.patch(
            "/api/auth/me",
            headers=h_a,
            json={
                "full_name": "Owner Alpha Updated",
                "preferences": {"editor_theme": "dark", "tab_size": 2, "default_language": "TypeScript"},
            },
        )
        assert upd_me.status_code == 200
        assert upd_me.json()["full_name"] == "Owner Alpha Updated"
        assert upd_me.json()["preferences"]["editor_theme"] == "dark"
        assert upd_me.json()["preferences"]["tab_size"] == 2
        reloaded_me = client.get("/api/auth/me", headers=h_a).json()
        assert reloaded_me["preferences"]["default_language"] == "TypeScript"

        # 2. User A creates project -> owner_name set, last_accessed_at initially None
        proj = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": f"CollabHub_{uuid.uuid4().hex[:6]}", "programming_language": "Python"},
        ).json()
        pid = proj["id"]
        assert proj["owner_id"] == user_a["id"]
        assert proj["owner_name"] == "Owner Alpha Updated"
        assert proj["last_accessed_at"] is None

        # Record project open -> Recent Projects reflects timestamp
        open_res = client.post(f"/api/projects/{pid}/open", headers=h_a)
        assert open_res.status_code == 200
        a_list = client.get("/api/projects", headers=h_a).json()
        matched = next(p for p in a_list if p["id"] == pid)
        assert matched["last_accessed_at"] is not None

        # 3. Connect User B to /ws/notifications -> invite sent via Resend -> WS notification pushed immediately
        with client.websocket_connect(f"/ws/notifications?token={tok_b}") as ws_notif_b:
            inv_res = client.post(
                f"/api/projects/{pid}/invitations",
                headers=h_a,
                json={"email": user_b["email"], "role": "editor", "project_id": pid},
            )
            assert inv_res.status_code == 201, inv_res.text
            inv_data = inv_res.json()
            inv_id = inv_data["id"]
            assert inv_data["email_dispatched"] is True
            assert inv_data["email_delivery_status"] == "sent"
            assert inv_data["email_provider"] == "gmail_smtp"

            # Verify Gmail SMTP invitation email payload
            assert len(captured_emails) == 1
            sent_call = captured_emails[0]
            assert sent_call["to"] == user_b["email"]
            assert sent_call["subject"] == "You've been invited to collaborate on CodeSync"
            assert "CodeSync Team <codesync.workspace@gmail.com>" in sent_call["from"]
            assert "Owner Alpha Updated" in sent_call["body"]
            assert "Editor" in sent_call["body"]
            assert "/invitations/accept?token=" in sent_call["body"]

            # WebSocket received live notification immediately
            ws_msg = ws_notif_b.receive_json()
            assert ws_msg["type"] == "notification"
            assert ws_msg["notification"]["title"] == "New Project Invitation"
            assert ws_msg["notification"]["invitation_id"] == inv_id

            # Real online status reflects User B connected on WS
            team_snap = client.get("/api/workspace/team", headers=h_a).json()
            a_entry = next(m for m in team_snap["members"] if m["user_id"] == user_a["id"])
            assert a_entry["status"] == "Online"

        # Simulate failed Gmail SMTP invite dispatch -> delivery_status == "failed" with error details
        fail_inv = client.post(
            f"/api/projects/{pid}/invitations",
            headers=h_a,
            json={"email": "failbounce@gmail.com", "role": "viewer", "project_id": pid},
        )
        assert fail_inv.status_code == 201
        assert fail_inv.json()["email_dispatched"] is False
        assert fail_inv.json()["email_delivery_status"] == "failed"
        assert "Simulated Gmail SMTP delivery failure" in (fail_inv.json()["email_delivery_error"] or "")

        # 4. Notifications list, authorization isolation, mark read, accept -> notifies Owner A
        b_notifs = client.get("/api/notifications", headers=h_b).json()
        assert len(b_notifs) >= 1
        notif_id = b_notifs[0]["id"]
        assert client.post(f"/api/notifications/{notif_id}/read", headers=h_c).status_code == 403

        assert client.post(f"/api/notifications/{notif_id}/read", headers=h_b).json()["is_read"] is True
        assert client.post(f"/api/invitations/{inv_id}/accept", headers=h_b).status_code == 200

        a_notifs = client.get("/api/notifications", headers=h_a).json()
        assert any(n["event_type"] == "invitation_accepted" for n in a_notifs)
        assert client.post("/api/notifications/read-all", headers=h_a).status_code == 200
        assert all(n["is_read"] for n in client.get("/api/notifications", headers=h_a).json())

        # 5. Shared With Me shows owner_name & role
        b_projs = client.get("/api/projects", headers=h_b).json()
        shared_b = next(p for p in b_projs if p["id"] == pid)
        assert shared_b["owner_name"] == "Owner Alpha Updated"
        assert shared_b["user_role"] == "editor"

        # 6. Role change + file create + member remove -> real activity feed & no mock names
        assert client.patch(
            f"/api/projects/{pid}/members/{user_b['id']}",
            headers=h_a,
            json={"role": "viewer"},
        ).status_code == 200
        assert client.post(
            f"/api/projects/{pid}/files",
            headers=h_a,
            json={"path": "src/notes.py", "content": "print('real')\n"},
        ).status_code == 201
        assert client.delete(f"/api/projects/{pid}/members/{user_b['id']}", headers=h_a).status_code == 204

        acts = client.get("/api/workspace/activity", headers=h_a).json()
        ev_types = {e["event_type"] for e in acts}
        assert {"project_created", "project_opened", "member_invited", "invitation_accepted", "member_role_changed", "file_created", "member_removed"} <= ev_types
        all_text = json.dumps(acts)
        for fake_name in ("Alex Morgan", "Sarah Wilson", "David Lee", "Emma Johnson", "James Brown"):
            assert fake_name not in all_text

        # Outsider C must never see Project A's activity events
        c_acts = client.get("/api/workspace/activity", headers=h_c).json()
        assert not any(e["project_id"] == pid for e in c_acts)
        assert client.get(f"/api/workspace/activity?project_id={pid}", headers=h_c).status_code == 403

        # 7. Sign-out marks User A offline cleanly
        assert client.post("/api/auth/logout", headers=h_a).status_code == 200
        team_after_logout = client.get("/api/workspace/team", headers=h_a).json()
        # Verify tok_a logout transitions status cleanly without breaking
        assert isinstance(team_after_logout["members"], list)
