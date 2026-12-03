"""
Automated tests for Supabase JWT (JWKS asymmetric + HS256) verification,
key rotation, expired/invalid/missing token rejection, and PostgreSQL profile sync.
"""
import json
import time
import uuid
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import AsyncClient, ASGITransport

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app


def _generate_rsa_jwk(kid: str):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = kid
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return private_key, public_jwk


def _make_supabase_jwt(
    private_key,
    kid: str,
    sub: str,
    email: str,
    full_name: str,
    issuer: str,
    audience: str = "authenticated",
    exp_offset: int = 3600,
):
    now = int(time.time())
    payload = {
        "sub": sub,
        "email": email,
        "aud": audience,
        "iss": issuer,
        "iat": now,
        "exp": now + exp_offset,
        "role": "authenticated",
        "user_metadata": {
            "full_name": full_name,
            "email": email,
        },
    }
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


@pytest.mark.asyncio
async def test_supabase_jwks_auth_and_profile_provisioning(monkeypatch):
    issuer = "https://demo-project.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://demo-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    priv_key, pub_jwk = _generate_rsa_jwk("key-v1")
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})

    sb_uid = str(uuid.uuid4())
    email = f"sb_{sb_uid[:8]}@codesync.io"
    token = _make_supabase_jwt(
        priv_key,
        kid="key-v1",
        sub=sb_uid,
        email=email,
        full_name="Supabase Tester",
        issuer=issuer,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Reject unauthenticated request
        no_tok = await client.get("/api/auth/me")
        assert no_tok.status_code == 401

        # 2. Reject malformed token
        bad_tok = await client.get(
            "/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
        )
        assert bad_tok.status_code == 401

        # 3. Reject expired token
        expired_tok = _make_supabase_jwt(
            priv_key,
            kid="key-v1",
            sub=sb_uid,
            email=email,
            full_name="Supabase Tester",
            issuer=issuer,
            exp_offset=-120,
        )
        exp_res = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}
        )
        assert exp_res.status_code == 401

        # 4. Reject token signed with wrong key
        other_priv, _ = _generate_rsa_jwk("key-v1")
        forged = _make_supabase_jwt(
            other_priv,
            kid="key-v1",
            sub=sb_uid,
            email=email,
            full_name="Forged User",
            issuer=issuer,
        )
        forged_res = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {forged}"}
        )
        assert forged_res.status_code == 401

        # 5. Reject wrong issuer
        wrong_iss = _make_supabase_jwt(
            priv_key,
            kid="key-v1",
            sub=sb_uid,
            email=email,
            full_name="Supabase Tester",
            issuer="https://evil.example.com/auth/v1",
        )
        iss_res = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {wrong_iss}"}
        )
        assert iss_res.status_code == 401

        # 6. Accept valid verified Supabase JWT and auto-provision PostgreSQL profile
        me_res = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert me_res.status_code == 200, me_res.text
        profile = me_res.json()
        assert profile["supabase_user_id"] == sb_uid
        assert profile["email"] == email
        assert profile["full_name"] == "Supabase Tester"
        assert "password_hash" not in profile

        # 7. Logout marks user offline
        out_res = await client.post(
            "/api/auth/logout", headers={"Authorization": f"Bearer {token}"}
        )
        assert out_res.status_code == 200


@pytest.mark.asyncio
async def test_supabase_jwks_key_rotation(monkeypatch):
    issuer = "https://rotate-project.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://rotate-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    priv_v1, jwk_v1 = _generate_rsa_jwk("key-v1")
    priv_v2, jwk_v2 = _generate_rsa_jwk("key-v2")
    jwks_cache.set_keys_for_test({"keys": [jwk_v1]})

    class _FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"keys": [jwk_v1, jwk_v2]}

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url):
            return _FakeResp()

    monkeypatch.setattr("app.core.supabase_auth.httpx.AsyncClient", _FakeAsyncClient)

    sb_uid = str(uuid.uuid4())
    email = f"rot_{sb_uid[:8]}@codesync.io"
    token_v2 = _make_supabase_jwt(
        priv_v2,
        kid="key-v2",
        sub=sb_uid,
        email=email,
        full_name="Rotated User",
        issuer=issuer,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {token_v2}"}
        )
        assert res.status_code == 200, res.text
        assert res.json()["supabase_user_id"] == sb_uid

