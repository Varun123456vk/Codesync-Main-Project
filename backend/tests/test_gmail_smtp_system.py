"""
Tests for CodeSync Official Gmail SMTP Delivery, Responsive Terra Templates,
Admin SMTP Status/Test Endpoints, Credential Redaction, and Invitation Workflow.
"""
import json
import smtplib
import time
import uuid
from unittest.mock import MagicMock

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app
from app.services.email_templates import (
    build_account_notification_email,
    build_invitation_accepted_email,
    build_invitation_rejected_or_cancelled_email,
    build_project_collaboration_email,
    build_workspace_invitation_email,
)
from app.services.smtp_service import SmtpAttachment, redact_sensitive_text, send_smtp_email


def _setup_jwks(monkeypatch):
    issuer = "https://smtp-sys.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://smtp-sys.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "codesync.workspace@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "abcd efgh ijkl mnop")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "codesync.workspace@gmail.com")
    monkeypatch.setattr(settings, "SMTP_FROM_NAME", "CodeSync Team")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 600)
    monkeypatch.setattr(settings, "RATE_LIMIT_INVITE_PER_MINUTE", 100)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "smtp-sys-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_user(client: TestClient, private_key, issuer: str, prefix: str):
    sb_uid = str(uuid.uuid4())
    email = f"{prefix}.{sb_uid[:8]}@gmail.com"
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
        headers={"kid": "smtp-sys-key"},
    )
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return {"Authorization": f"Bearer {token}"}, me.json()


def test_email_templates_render_consistent_terra_html_and_plaintext():
    subj_a, txt_a, html_a = build_workspace_invitation_email(
        inviter_name="Owner Alpha",
        workspace_or_project_name="CoreAPI",
        assigned_role="editor",
        invite_url="https://codesync.app/invitations/accept?token=tok123",
        expires_at_label="Dec 11, 2026 at 10:00 UTC",
    )
    assert subj_a == "You've been invited to collaborate on CodeSync"
    assert "Owner Alpha" in txt_a and "CoreAPI" in txt_a and "Editor" in txt_a
    assert "Accept Invitation" in html_a and "#4A7C59" in html_a and "<script" not in html_a.lower()

    subj_b, txt_b, html_b = build_invitation_accepted_email(
        owner_name="Owner Alpha",
        collaborator_name="Builder Beta",
        collaborator_email="beta@gmail.com",
        workspace_or_project_name="CoreAPI",
        assigned_role="editor",
        workspace_url="https://codesync.app/workspace/team",
    )
    assert subj_b == "Your CodeSync invitation was accepted"
    assert "Builder Beta" in txt_b and "CoreAPI" in html_b

    subj_c, txt_c, _ = build_invitation_rejected_or_cancelled_email(
        recipient_name="Owner Alpha",
        actor_email="gamma@gmail.com",
        workspace_or_project_name="CoreAPI",
        assigned_role="viewer",
        outcome="rejected",
        workspace_url="https://codesync.app/workspace/team",
    )
    assert "rejected" in subj_c.lower() and "gamma@gmail.com" in txt_c

    subj_d, txt_d, html_d = build_project_collaboration_email(
        recipient_name="Beta",
        shared_by_name="Owner Alpha",
        project_name="CoreAPI",
        assigned_role="editor",
        project_url="https://codesync.app/projects/1/ide",
    )
    assert "CoreAPI" in subj_d and "Open Project" in html_d and "Editor" in txt_d

    subj_e, txt_e, _ = build_account_notification_email(
        recipient_name="Owner Alpha",
        event_title="Security Alert",
        summary="New token rotated",
    )
    assert "Security Alert" in subj_e and "New token rotated" in txt_e


async def test_smtp_starttls_auth_retry_and_redaction(monkeypatch):
    _setup_jwks(monkeypatch)
    sent_messages = []
    calls = {"count": 0}

    class _MockSMTP:
        def __init__(self, host, port, timeout=None):
            self.host = host
            self.port = port
            self.timeout = timeout
            self.tls_started = False
            self.logged_in = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            self.tls_started = True

        def login(self, user, password):
            assert user == "codesync.workspace@gmail.com"
            assert password == "abcdefghijklmnop"
            self.logged_in = True

        def send_message(self, msg):
            calls["count"] += 1
            if calls["count"] == 1:
                raise smtplib.SMTPServerDisconnected("Transient drop")
            sent_messages.append(msg)
            return {}

        def noop(self):
            return (250, b"OK")

        def quit(self):
            pass

    monkeypatch.setattr("app.services.smtp_service.smtplib.SMTP", _MockSMTP)

    res = await send_smtp_email(
        to="collab@gmail.com",
        subject="SMTP Retry Test",
        text_body="Plain body",
        html_body="<p>HTML body</p>",
        reply_to="support@codesync.io",
        attachments=[SmtpAttachment(filename="info.txt", content_type="text/plain", data=b"hello")],
    )
    assert res.dispatched is True
    assert res.provider == "gmail_smtp"
    assert calls["count"] == 2
    assert len(sent_messages) == 1
    assert "CodeSync Team <codesync.workspace@gmail.com>" in sent_messages[0]["From"]
    assert sent_messages[0]["Reply-To"] == "support@codesync.io"

    # Verify password redaction
    redacted = redact_sensitive_text("Error echoing secret abcd efgh ijkl mnop and abcdefghijklmnop")
    assert "abcd efgh ijkl mnop" not in (redacted or "")
    assert "abcdefghijklmnop" not in (redacted or "")
    assert "[REDACTED]" in (redacted or "")


def test_admin_smtp_status_test_endpoint_and_invitation_flow(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    captured_msgs = []

    class _MockSMTP:
        def __init__(self, host, port, timeout=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, user, password):
            pass

        def noop(self):
            return (250, b"OK")

        def send_message(self, msg):
            captured_msgs.append(msg)
            return {}

        def quit(self):
            pass

    monkeypatch.setattr("app.services.smtp_service.smtplib.SMTP", _MockSMTP)

    with TestClient(app) as client:
        h_a, user_a = _mint_user(client, private_key, issuer, "smtpa")
        h_b, user_b = _mint_user(client, private_key, issuer, "smtpb")

        # Admin status endpoint never exposes SMTP configuration or SMTP_PASSWORD
        st = client.get("/api/admin/email/status", headers=h_a)
        assert st.status_code == 200
        assert st.json()["configured"] is True
        assert "smtp_host" not in st.json()
        assert "smtp_port" not in st.json()
        assert "smtp_from_email" not in st.json()
        assert "abcd efgh ijkl mnop" not in json.dumps(st.json())

        # Admin test email endpoint delivers real test email
        test_res = client.post(
            "/api/admin/email/test",
            headers=h_a,
            json={"recipient_email": user_b["email"]},
        )
        assert test_res.status_code == 200
        assert test_res.json()["ok"] is True
        assert test_res.json()["status"]["last_test_status"] == "ok"
        assert len(captured_msgs) == 1

        # Owner invites Account B -> delivered via Gmail SMTP -> B accepts -> Owner gets accepted email
        proj = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": "SmtpProj", "programming_language": "Python"},
        ).json()
        inv = client.post(
            f"/api/projects/{proj['id']}/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "editor", "project_id": proj["id"]},
        )
        assert inv.status_code == 201
        assert inv.json()["email_dispatched"] is True
        assert inv.json()["email_provider"] == "gmail_smtp"
        assert len(captured_msgs) == 2
        assert captured_msgs[1]["Subject"] == "You've been invited to collaborate on CodeSync"

        acc = client.post(f"/api/invitations/{inv.json()['id']}/accept", headers=h_b)
        assert acc.status_code == 200
        assert len(captured_msgs) == 3
        assert captured_msgs[2]["Subject"] == "Your CodeSync invitation was accepted"

        # Account B (editor-only) is blocked from /api/admin/email/status (403)
        assert client.get("/api/admin/email/status", headers=h_b).status_code == 403
