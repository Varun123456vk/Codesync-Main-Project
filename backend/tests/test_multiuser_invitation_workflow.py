"""
Comprehensive Multi-User Invitation, Acceptance/Rejection, Owner Email Notification,
Session Persistence, and Real-Time Collaboration RBAC Tests (4 Independent Accounts).
"""
import asyncio
import hashlib
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import jwt
import pycrdt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app
from app.models.invitation import Invitation


async def _run_db(fn):
    engine = create_async_engine(settings.DATABASE_URL)
    try:
        async with AsyncSession(engine) as session:
            return await fn(session)
    finally:
        await engine.dispose()


def _setup_jwks(monkeypatch):
    issuer = "https://multiuser-e2e.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://multiuser-e2e.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 600)
    monkeypatch.setattr(settings, "RATE_LIMIT_INVITE_PER_MINUTE", 100)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "multiuser-e2e-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_gmail_user(client: TestClient, private_key, issuer: str, prefix: str, display_name: str):
    uid = str(uuid.uuid4())
    email = f"{prefix}.{uid[:8]}@gmail.com"
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": uid,
            "email": email,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": display_name},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "multiuser-e2e-key"},
    )
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return token, {"Authorization": f"Bearer {token}"}, me.json()


def _extract_token(invite_url: str) -> str:
    return parse_qs(urlparse(invite_url).query)["token"][0]


def test_full_multiuser_invitation_workflow_with_email_rejection_and_yjs(monkeypatch):
    """
    Validates end-to-end across 4 independent Gmail accounts:
      User A (Owner of Alpha), User B (Editor), User C (Rejects then accepts as Viewer/Editor), User D (Outsider & Owner of Beta).
    """
    private_key, issuer = _setup_jwks(monkeypatch)

    captured_emails: list[dict] = []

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

        def send_message(self, msg):
            plain_part = msg.get_body(preferencelist=("plain",))
            captured_emails.append(
                {
                    "to": [str(msg["To"])],
                    "subject": str(msg["Subject"]),
                    "text": plain_part.get_content() if plain_part else "",
                }
            )
            return {}

        def quit(self):
            pass

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "codesync.workspace@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-app-password")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "codesync.workspace@gmail.com")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr("app.services.smtp_service.smtplib.SMTP", _MockSMTP)

    with TestClient(app) as client:
        tok_a, h_a, user_a = _mint_gmail_user(client, private_key, issuer, "ownera", "Owner Alpha")
        tok_b, h_b, user_b = _mint_gmail_user(client, private_key, issuer, "collabb", "Builder Beta")
        tok_c, h_c, user_c = _mint_gmail_user(client, private_key, issuer, "collabc", "Reviewer Gamma")
        tok_d, h_d, user_d = _mint_gmail_user(client, private_key, issuer, "outsiderd", "Owner Delta")

        # User A creates Project Alpha; User D creates isolated Project Beta
        alpha = client.post(
            "/api/projects",
            headers=h_a,
            json={
                "name": f"Alpha-Workspace-{uuid.uuid4().hex[:5]}",
                "description": "Real-time distributed Python backend for Project Alpha",
                "visibility": "private",
                "programming_language": "Python",
            },
        )
        assert alpha.status_code == 201, alpha.text
        alpha_proj = alpha.json()
        alpha_id = alpha_proj["id"]

        beta = client.post(
            "/api/projects",
            headers=h_d,
            json={
                "name": f"Beta-Isolated-{uuid.uuid4().hex[:5]}",
                "description": "Private User D project",
                "visibility": "private",
                "programming_language": "Python",
            },
        )
        assert beta.status_code == 201, beta.text
        beta_id = beta.json()["id"]

        # Scenario 1: User A invites User B (Editor) -> real email dispatched, hashed token saved, pending only
        inv_b_res = client.post(
            f"/api/projects/{alpha_id}/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "editor", "project_id": alpha_id},
        )
        assert inv_b_res.status_code == 201, inv_b_res.text
        inv_b = inv_b_res.json()
        assert inv_b["status"] == "pending"
        assert inv_b["email_dispatched"] is True
        assert inv_b["owner_email"] == user_a["email"]
        assert inv_b["project_description"] == alpha_proj["description"]
        assert len(captured_emails) == 1
        assert captured_emails[0]["to"] == [user_b["email"]]

        raw_tok_b = _extract_token(inv_b["invite_url"])
        expected_hash_b = hashlib.sha256(raw_tok_b.encode("utf-8")).hexdigest()

        async def _check_hash(session: AsyncSession):
            row = (
                await session.execute(select(Invitation).where(Invitation.id == uuid.UUID(inv_b["id"])))
            ).scalar_one()
            return row.invitation_token_hash

        assert asyncio.run(_run_db(_check_hash)) == expected_hash_b
        assert client.get(f"/api/projects/{alpha_id}", headers=h_b).status_code == 403

        # Scenario 2: User B inspects incoming modal data & accepts -> Owner gets notified & User B joins
        my_invs_b = client.get("/api/invitations/me", headers=h_b).json()
        matching_b = next(i for i in my_invs_b if i["id"] == inv_b["id"])
        assert matching_b["owner_name"] == "Owner Alpha"
        assert matching_b["owner_email"] == user_a["email"]
        assert matching_b["project_description"] == alpha_proj["description"]

        preview_b = client.get(f"/api/invitations/preview?token={raw_tok_b}", headers=h_b).json()
        assert preview_b["owner_email"] == user_a["email"]
        assert preview_b["project_description"] == alpha_proj["description"]
        assert preview_b["created_at"] is not None
        assert preview_b["can_accept"] is True

        acc_b = client.post(
            f"/api/invitations/{inv_b['id']}/accept",
            headers=h_b,
            json={"token": raw_tok_b},
        )
        assert acc_b.status_code == 200, acc_b.text
        assert acc_b.json()["status"] == "accepted"
        assert acc_b.json()["responded_at"] is not None
        assert len(captured_emails) == 2
        assert captured_emails[1]["to"] == [user_a["email"]]

        # Scenario 3: User A invites User C (Editor) -> User D (wrong user) is blocked; User C rejects -> Owner in-app + email
        inv_c_res = client.post(
            f"/api/projects/{alpha_id}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "editor", "project_id": alpha_id},
        )
        assert inv_c_res.status_code == 201
        inv_c = inv_c_res.json()

        assert client.post(f"/api/invitations/{inv_c['id']}/reject", headers=h_d).status_code == 403
        assert client.post(f"/api/invitations/{inv_c['id']}/accept", headers=h_d).status_code == 403

        rej_c = client.post(f"/api/invitations/{inv_c['id']}/reject", headers=h_c)
        assert rej_c.status_code == 200, rej_c.text
        rej_data = rej_c.json()
        assert rej_data["status"] == "rejected"
        assert rej_data["responded_at"] is not None
        assert client.get(f"/api/projects/{alpha_id}", headers=h_c).status_code == 403
        assert client.post(f"/api/invitations/{inv_c['id']}/accept", headers=h_c).status_code == 400

        # Owner in-app notification & email notification verified
        a_notifs = client.get("/api/notifications", headers=h_a).json()
        rej_notif = next(
            (n for n in a_notifs if n["invitation_id"] == inv_c["id"] and n["event_type"] == "invitation_declined"),
            None,
        )
        assert rej_notif is not None
        assert rej_notif["description"] == f"Your invitation to {user_c['email']} for {alpha_proj['name']} was rejected."
        assert rej_notif["meta"]["response_email_dispatched"] is True

        owner_rej_mail = captured_emails[-1]
        assert owner_rej_mail["to"] == [user_a["email"]]
        assert f"Your invitation to {user_c['email']} for {alpha_proj['name']} was rejected." in owner_rej_mail["text"]

        # Owner sees Rejected invitation in workspace invitation history
        a_invs = client.get("/api/invitations", headers=h_a).json()
        assert next(i for i in a_invs if i["id"] == inv_c["id"])["status"] == "rejected"

        # Scenario 5: Re-invite User C as Editor -> accept -> A, B, C collaborate simultaneously on Yjs, then Viewer restriction
        inv_c2 = client.post(
            f"/api/projects/{alpha_id}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "editor", "project_id": alpha_id},
        ).json()
        assert client.post(f"/api/invitations/{inv_c2['id']}/accept", headers=h_c).status_code == 200

        alpha_files = client.get(f"/api/projects/{alpha_id}/files", headers=h_a).json()
        fid = alpha_files[0]["id"]
        room = f"{alpha_id}:{fid}"

        doc_b = pycrdt.Doc()
        txt_b = doc_b.get("monaco", type=pycrdt.Text)
        before = doc_b.get_state()
        txt_b.insert(0, "# collaborative line from User B\n")
        frame_b = bytes([0, 2]) + doc_b.get_update(before)

        with (
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_a}") as ws_a,
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_b}") as ws_b,
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_c}") as ws_c,
        ):
            ws_b.send_bytes(frame_b)
            assert ws_a.receive_bytes() == frame_b
            assert ws_c.receive_bytes() == frame_b

        # Downgrade User C to Viewer -> REST write denied (403) & Yjs edits suppressed while read/receive stays active
        assert client.patch(
            f"/api/projects/{alpha_id}/members/{user_c['id']}",
            headers=h_a,
            json={"role": "viewer"},
        ).status_code == 200
        assert client.post(
            f"/api/projects/{alpha_id}/files",
            headers=h_c,
            json={"path": "src/blocked.py", "content": "pass\n"},
        ).status_code == 403
        assert client.get(f"/api/projects/{alpha_id}/files", headers=h_c).status_code == 200

        # Scenario 6: Cross-account isolation — A/B/C cannot access Beta; D cannot access Alpha
        for headers in (h_a, h_b, h_c):
            assert client.get(f"/api/projects/{beta_id}", headers=headers).status_code == 403
        assert client.get(f"/api/projects/{alpha_id}", headers=h_d).status_code == 403

        # Scenario 7: Cancel/Revoke & Expiry handling
        inv_cancel = client.post(
            f"/api/projects/{alpha_id}/invitations",
            headers=h_a,
            json={"email": user_d["email"], "role": "viewer", "project_id": alpha_id},
        ).json()
        assert client.post(f"/api/invitations/{inv_cancel['id']}/cancel", headers=h_a).json()["status"] == "revoked"
        assert client.post(f"/api/invitations/{inv_cancel['id']}/accept", headers=h_d).status_code == 400

        inv_exp = client.post(
            f"/api/projects/{alpha_id}/invitations",
            headers=h_a,
            json={"email": user_d["email"], "role": "viewer", "project_id": alpha_id},
        ).json()

        async def _force_expire(session: AsyncSession):
            await session.execute(
                update(Invitation)
                .where(Invitation.id == uuid.UUID(inv_exp["id"]))
                .values(expires_at=datetime.now(timezone.utc) - timedelta(hours=1))
            )
            await session.commit()

        asyncio.run(_run_db(_force_expire))
        assert client.post(f"/api/invitations/{inv_exp['id']}/accept", headers=h_d).status_code == 400

        # Scenario 8: Unconfigured email returns response_email_dispatched=False honestly without crashing reject
        monkeypatch.setattr(settings, "SMTP_HOST", "")
        monkeypatch.setattr(settings, "SMTP_USERNAME", "")
        monkeypatch.setattr(settings, "SMTP_USER", "")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
        inv_honest = client.post(
            f"/api/projects/{alpha_id}/invitations",
            headers=h_a,
            json={"email": user_d["email"], "role": "editor", "project_id": alpha_id},
        ).json()
        assert inv_honest["email_dispatched"] is False
        assert inv_honest["email_delivery_status"] == "not_configured"
        assert client.post(f"/api/invitations/{inv_honest['id']}/reject", headers=h_d).status_code == 200
        latest_a_notifs = client.get("/api/notifications", headers=h_a).json()
        honest_notif = next(n for n in latest_a_notifs if n["invitation_id"] == inv_honest["id"])
        assert honest_notif["meta"]["response_email_dispatched"] is False
        assert honest_notif["meta"]["response_email_status"] == "not_configured"

        # Persistence verification: User B still sees Project Alpha under /api/projects
        b_list = client.get("/api/projects", headers=h_b).json()
        assert any(p["id"] == alpha_id and p["user_role"] == "editor" for p in b_list)
