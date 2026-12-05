"""
Phase 1 Master Verification: Presence/Activity APIs, Member Removal Revocation,
and Supabase RLS Policy Coverage.
"""
import json
import time
import uuid
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app


def _setup_jwks(monkeypatch):
    issuer = "https://phase1-master.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://phase1-master.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1000)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "p1-key"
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
            "user_metadata": {"full_name": f"Phase1 {tag}"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "p1-key"},
    )
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    return token, headers, me.json()


def test_project_presence_activity_and_member_revocation(monkeypatch):
    pk, issuer = _setup_jwks(monkeypatch)

    with TestClient(app) as client:
        _, owner_headers, _ = _mint_user(client, pk, issuer, "owner")
        editor_tok, editor_headers, editor_me = _mint_user(client, pk, issuer, "editor")
        stranger_tok, stranger_headers, _ = _mint_user(client, pk, issuer, "stranger")

        proj = client.post(
            "/api/projects",
            headers=owner_headers,
            json={"name": "Phase1 Master Proj", "description": "collab"},
        )
        assert proj.status_code in (200, 201)
        project_id = proj.json()["id"]

        # Invite & accept editor
        inv = client.post(
            f"/api/projects/{project_id}/invitations",
            headers=owner_headers,
            json={"email": editor_me["email"], "role": "editor"},
        )
        assert inv.status_code in (200, 201)
        acc = client.post(f"/api/invitations/{inv.json()['id']}/accept", headers=editor_headers)
        assert acc.status_code == 200

        # Authorized editor can read presence & activity
        pres = client.get(f"/api/projects/{project_id}/presence", headers=editor_headers)
        assert pres.status_code == 200
        assert pres.json()["project_id"] == project_id

        act = client.get(f"/api/projects/{project_id}/activity", headers=editor_headers)
        assert act.status_code == 200
        assert isinstance(act.json(), list)
        assert len(act.json()) >= 1

        # Stranger is denied REST + WebSocket access
        assert client.get(f"/api/projects/{project_id}/presence", headers=stranger_headers).status_code == 403
        assert client.get(f"/api/projects/{project_id}/activity", headers=stranger_headers).status_code == 403
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/projects/{project_id}?token={stranger_tok}"):
                pass

        # Remove editor -> immediate REST + WS revocation
        rm = client.delete(
            f"/api/projects/{project_id}/members/{editor_me['id']}",
            headers=owner_headers,
        )
        assert rm.status_code == 204
        assert client.get(f"/api/projects/{project_id}/presence", headers=editor_headers).status_code == 403
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/projects/{project_id}?token={editor_tok}"):
                pass


def test_supabase_rls_policies_cover_all_core_tables():
    rls_path = Path(__file__).resolve().parents[2] / "supabase" / "rls_policies.sql"
    sql = rls_path.read_text(encoding="utf-8")
    for table in (
        "users",
        "projects",
        "project_members",
        "project_invitations",
        "files",
        "file_snapshots",
        "source_revision_events",
        "yjs_documents",
        "activity_events",
        "notifications",
        "debug_sessions",
        "project_runs",
        "email_integrations",
        "github_connections",
    ):
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in sql
    assert "pm.role IN ('owner', 'admin', 'editor')" in sql
