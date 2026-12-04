"""
Comprehensive Supabase Admin `inviteUserByEmail` & Collaboration Workspace Tests (Section 10).
Covers Test A, Test B, Test C, invalid email, duplicate invite, existing registered user,
expired/cancelled/invalid tokens, unauthorized requests, network/delivery failure, and
workspace-level invitations with zero projects.
"""
import asyncio
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import update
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
    issuer = "https://sb-invite-e2e.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://sb-invite-e2e.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "sb-service-role-secret-test")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 600)
    monkeypatch.setattr(settings, "RATE_LIMIT_INVITE_PER_MINUTE", 100)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "sb-invite-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_account(client: TestClient, private_key, issuer: str, prefix: str):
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
        headers={"kid": "sb-invite-key"},
    )
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return token, {"Authorization": f"Bearer {token}"}, me.json()


def test_supabase_invite_collaborator_end_to_end_and_edge_cases(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    supabase_invite_calls: list[dict] = []
    invite_behavior = {"mode": "ok"}

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _MockSupabaseAdminClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, params=None, headers=None, json=None):
            supabase_invite_calls.append({"url": url, "params": params, "headers": headers, "json": json})
            if invite_behavior["mode"] == "network_error":
                raise httpx.ConnectError("DNS lookup failed")
            if invite_behavior["mode"] == "delivery_error":
                return _FakeResp(500, {"msg": "Supabase SMTP rate limit exceeded"})
            if invite_behavior["mode"] == "existing_user":
                return _FakeResp(422, {"msg": "A user with this email address has already been registered"})
            return _FakeResp(200, {"id": str(uuid.uuid4()), "email": (json or {}).get("email")})

    monkeypatch.setattr("app.services.invitation_service.httpx.AsyncClient", _MockSupabaseAdminClient)

    with TestClient(app) as client:
        _, h_a, user_a = _mint_account(client, private_key, issuer, "owner_a")
        _, h_b, user_b = _mint_account(client, private_key, issuer, "collab_b")
        _, h_c, user_c = _mint_account(client, private_key, issuer, "outsider_c")

        # Workspace-level invitation even when Account A has 0 projects!
        ws_inv = client.post(
            "/api/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "editor"},
        )
        assert ws_inv.status_code == 201, ws_inv.text
        ws_inv_data = ws_inv.json()
        assert ws_inv_data["status"] == "pending"
        assert ws_inv_data["email_dispatched"] is True
        assert ws_inv_data["email_provider"] == "supabase_auth"
        assert ws_inv_data["invited_supabase_user_id"] is not None
        assert len(supabase_invite_calls) == 1
        assert supabase_invite_calls[0]["url"] == "https://sb-invite-e2e.supabase.co/auth/v1/invite"
        assert supabase_invite_calls[0]["headers"]["apikey"] == "sb-service-role-secret-test"
        assert "/auth/callback?redirect=" in supabase_invite_calls[0]["json"]["redirect_to"]

        # Duplicate pending workspace invitation rejected (409)
        dup_ws = client.post(
            "/api/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "editor"},
        )
        assert dup_ws.status_code == 409

        # Invalid email & self-invite validation
        assert client.post("/api/invitations", headers=h_a, json={"email": "not-an-email", "role": "editor"}).status_code == 422
        assert client.post("/api/invitations", headers=h_a, json={"email": user_a["email"], "role": "editor"}).status_code == 400

        # Account B accepts workspace-level invitation -> appears in Account A's Team Directory
        ws_token = parse_qs(urlparse(ws_inv_data["invite_url"]).query)["token"][0]
        acc_ws = client.post(
            f"/api/invitations/{ws_inv_data['id']}/accept",
            headers=h_b,
            json={"token": ws_token},
        )
        assert acc_ws.status_code == 200, acc_ws.text
        assert acc_ws.json()["status"] == "accepted"
        assert acc_ws.json()["accepted_at"] is not None

        team_a = client.get("/api/workspace/team", headers=h_a).json()
        assert any(m["user_id"] == user_b["id"] and m["role"] == "editor" for m in team_a["members"])

        # Account A creates Project Allowed & Project Restricted
        proj_allowed = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": "AllowedProj", "visibility": "private", "programming_language": "Python"},
        ).json()
        proj_restricted = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": "RestrictedProj", "visibility": "private", "programming_language": "Python"},
        ).json()

        # Test A: Account A invites Account B to AllowedProj
        inv_proj = client.post(
            f"/api/projects/{proj_allowed['id']}/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "viewer", "project_id": proj_allowed["id"]},
        )
        assert inv_proj.status_code == 201
        inv_proj_id = inv_proj.json()["id"]
        proj_token = parse_qs(urlparse(inv_proj.json()["invite_url"]).query)["token"][0]

        # Duplicate pending project invite blocked (409)
        assert (
            client.post(
                f"/api/projects/{proj_allowed['id']}/invitations",
                headers=h_a,
                json={"email": user_b["email"], "role": "viewer", "project_id": proj_allowed["id"]},
            ).status_code
            == 409
        )

        # Test B: Account B accepts AllowedProj -> appears in Team Directory with project & viewer role
        assert (
            client.post(
                f"/api/invitations/{inv_proj_id}/accept",
                headers=h_b,
                json={"token": proj_token},
            ).status_code
            == 200
        )
        assert client.get(f"/api/projects/{proj_allowed['id']}", headers=h_b).status_code == 200

        # Test C: Account B attempts to access unauthorized RestrictedProj -> 403 Denied
        assert client.get(f"/api/projects/{proj_restricted['id']}", headers=h_b).status_code == 403
        # Account B (viewer) cannot send project invitations (403)
        assert (
            client.post(
                f"/api/projects/{proj_allowed['id']}/invitations",
                headers=h_b,
                json={"email": user_c["email"], "role": "editor", "project_id": proj_allowed["id"]},
            ).status_code
            == 403
        )

        # Invalid token preview returns 404
        assert client.get("/api/invitations/preview?token=completely_invalid_token_xyz", headers=h_c).status_code == 404

        # Existing registered user (GoTrue 422) -> status pending + existing_user delivery status
        invite_behavior["mode"] = "existing_user"
        inv_existing = client.post(
            f"/api/projects/{proj_restricted['id']}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "editor", "project_id": proj_restricted["id"]},
        )
        assert inv_existing.status_code == 201
        assert inv_existing.json()["email_delivery_status"] == "existing_user"
        assert inv_existing.json()["status"] == "pending"

        # Cancel pending invitation -> accept fails 400
        assert client.post(f"/api/invitations/{inv_existing.json()['id']}/cancel", headers=h_a).json()["status"] == "revoked"
        assert client.post(f"/api/invitations/{inv_existing.json()['id']}/accept", headers=h_c).status_code == 400

        # Network failure & email delivery failure are reported honestly without crashing
        invite_behavior["mode"] = "network_error"
        inv_net = client.post(
            f"/api/projects/{proj_restricted['id']}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "editor", "project_id": proj_restricted["id"]},
        )
        assert inv_net.status_code == 201
        assert inv_net.json()["email_dispatched"] is False
        assert inv_net.json()["email_delivery_status"] == "failed"
        assert "DNS lookup failed" in (inv_net.json()["email_delivery_error"] or "")

        invite_behavior["mode"] = "delivery_error"
        resent = client.post(f"/api/invitations/{inv_net.json()['id']}/resend", headers=h_a)
        assert resent.status_code == 200
        assert resent.json()["email_dispatched"] is False
        assert resent.json()["email_delivery_status"] == "failed"

        # Expired invitation rejected (400)
        async def _expire(session: AsyncSession):
            await session.execute(
                update(Invitation)
                .where(Invitation.id == uuid.UUID(inv_net.json()["id"]))
                .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
            )
            await session.commit()

        asyncio.run(_run_db(_expire))
        assert client.post(f"/api/invitations/{inv_net.json()['id']}/accept", headers=h_c).status_code == 400
