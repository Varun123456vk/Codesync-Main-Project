"""
Owner-Controlled Project Collaboration & Access Management Tests (TESTS A-I)
plus Ownership Transfer, Single-Use Token Hashing, Resend/Revoke/Decline, and Rate Limiting.
"""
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


async def _run_db_query(fn):
    engine = create_async_engine(settings.DATABASE_URL)
    try:
        async with AsyncSession(engine) as session:
            return await fn(session)
    finally:
        await engine.dispose()


def _setup_jwks(monkeypatch):
    issuer = "https://owner-acl.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://owner-acl.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 600)
    monkeypatch.setattr(settings, "RATE_LIMIT_INVITE_PER_MINUTE", 100)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "owner-acl-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_user(client: TestClient, private_key, issuer: str, prefix: str):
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
            "user_metadata": {"full_name": f"{prefix.title()} Member"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "owner-acl-key"},
    )
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return token, {"Authorization": f"Bearer {token}"}, me.json()


def _extract_raw_token(invite_url: str) -> str:
    parsed = urlparse(invite_url)
    return parse_qs(parsed.query)["token"][0]


def test_owner_access_control_tests_a_through_i(monkeypatch):
    """Comprehensive workflow validation covering TEST A through TEST I."""
    private_key, issuer = _setup_jwks(monkeypatch)

    with TestClient(app) as client:
        tok_a, h_a, user_a = _mint_user(client, private_key, issuer, "ownera")
        tok_b, h_b, user_b = _mint_user(client, private_key, issuer, "collabb")
        tok_c, h_c, _ = _mint_user(client, private_key, issuer, "outsiderc")

        # TEST A — User A creates a project and becomes owner; private project excludes others
        create_res = client.post(
            "/api/projects",
            headers=h_a,
            json={
                "name": f"OwnerSecret_{uuid.uuid4().hex[:6]}",
                "visibility": "private",
                "programming_language": "Python",
                "template": "Basic Project",
            },
        )
        assert create_res.status_code == 201, create_res.text
        proj = create_res.json()
        pid = proj["id"]
        assert proj["owner_id"] == user_a["id"]
        assert proj["user_role"] == "owner"

        # TEST F — Uninvited User C attempts to access private project -> 403
        assert client.get(f"/api/projects/{pid}", headers=h_c).status_code == 403
        assert client.get(f"/api/projects/{pid}/files", headers=h_c).status_code == 403
        c_list = client.get("/api/projects", headers=h_c).json()
        assert not any(p["id"] == pid for p in c_list)

        # User C cannot escalate themselves or alter members
        assert (
            client.patch(
                f"/api/projects/{pid}/members/{user_a['id']}",
                headers=h_c,
                json={"role": "owner"},
            ).status_code
            == 403
        )

        # TEST B — User A invites User B as Editor
        inv_res = client.post(
            f"/api/projects/{pid}/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "editor", "project_id": pid},
        )
        assert inv_res.status_code == 201, inv_res.text
        inv_data = inv_res.json()
        inv_id = inv_data["id"]
        assert inv_data["status"] == "pending"
        assert inv_data["assigned_role"] == "editor"
        assert inv_data["invite_url"]
        raw_token = _extract_raw_token(inv_data["invite_url"])
        expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

        # Verify DB stores only SHA-256 hash and NEVER raw token
        async def _verify_db_hash(session: AsyncSession):
            db_inv = (
                await session.execute(select(Invitation).where(Invitation.id == uuid.UUID(inv_id)))
            ).scalar_one()
            return db_inv.invitation_token_hash

        import asyncio
        stored_hash = asyncio.run(_run_db_query(_verify_db_hash))
        assert stored_hash == expected_hash
        assert raw_token not in (stored_hash or "")

        # Before explicit acceptance, User B does NOT have project access (pending invite != membership)
        assert client.get(f"/api/projects/{pid}", headers=h_b).status_code == 403
        assert not any(p["id"] == pid for p in client.get("/api/projects", headers=h_b).json())

        # TEST I — User C (different email) cannot accept User B's invitation
        wrong_preview = client.get(f"/api/invitations/preview?token={raw_token}", headers=h_c)
        assert wrong_preview.status_code == 200
        assert wrong_preview.json()["email_matches"] is False
        assert wrong_preview.json()["can_accept"] is False
        wrong_accept = client.post(
            f"/api/invitations/{inv_id}/accept",
            headers=h_c,
            json={"token": raw_token},
        )
        assert wrong_accept.status_code == 403

        # TEST C — User B previews and accepts invitation -> sees project under Shared With Me (not owner)
        preview_b = client.get(f"/api/invitations/preview?token={raw_token}", headers=h_b)
        assert preview_b.status_code == 200
        assert preview_b.json()["email_matches"] is True
        assert preview_b.json()["can_accept"] is True
        assert preview_b.json()["assigned_role"] == "editor"

        acc_b = client.post(
            f"/api/invitations/{inv_id}/accept",
            headers=h_b,
            json={"token": raw_token},
        )
        assert acc_b.status_code == 200, acc_b.text
        assert acc_b.json()["status"] == "accepted"

        b_projs = client.get("/api/projects", headers=h_b).json()
        b_shared = next((p for p in b_projs if p["id"] == pid), None)
        assert b_shared is not None
        assert b_shared["user_role"] == "editor"
        assert b_shared["owner_id"] == user_a["id"]

        # TEST H (replay / already-used token) — re-accepting same single-use invitation or token fails
        replay = client.post(
            f"/api/invitations/{inv_id}/accept",
            headers=h_b,
            json={"token": raw_token},
        )
        assert replay.status_code == 400
        assert client.get(f"/api/invitations/preview?token={raw_token}", headers=h_b).status_code == 404

        # TEST D — User B edits project code and User A receives changes through Yjs
        files = client.get(f"/api/projects/{pid}/files", headers=h_a).json()
        fid = files[0]["id"]
        room = f"{pid}:{fid}"
        doc_b = pycrdt.Doc()
        txt_b = doc_b.get("monaco", type=pycrdt.Text)

        def _encode(d, fn):
            before = d.get_state()
            fn()
            upd = d.get_update(before)
            return bytes([0, 2]) + upd

        with (
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_a}") as ws_a,
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_b}") as ws_b,
        ):
            frame = _encode(doc_b, lambda: txt_b.insert(0, "# edit by User B\n"))
            ws_b.send_bytes(frame)
            relayed = ws_a.receive_bytes()
            assert relayed == frame

        # TEST G — Downgrade User B to Viewer -> REST & Yjs edits rejected on backend
        patch_viewer = client.patch(
            f"/api/projects/{pid}/members/{user_b['id']}",
            headers=h_a,
            json={"role": "viewer"},
        )
        assert patch_viewer.status_code == 200
        assert patch_viewer.json()["role"] == "viewer"
        assert (
            client.post(
                f"/api/projects/{pid}/files",
                headers=h_b,
                json={"path": "src/denied.py", "content": "x = 1\n"},
            ).status_code
            == 403
        )
        with (
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_a}") as ws_a,
            client.websocket_connect(f"/ws/yjs/{room}?token={tok_b}") as ws_viewer,
        ):
            # Drain initial Yjs state replay pushed to newly connected viewer
            replayed = ws_viewer.receive_bytes()
            assert b"edit by User B" in replayed

            ws_viewer.send_bytes(bytes([0, 2, 7, 7]))
            sentinel = bytes([0, 2, 1, 2, 3])
            ws_a.send_bytes(sentinel)
            assert ws_viewer.receive_bytes() == sentinel

        # TEST E — Owner removes User B -> User B loses REST & WebSocket access immediately
        del_res = client.delete(f"/api/projects/{pid}/members/{user_b['id']}", headers=h_a)
        assert del_res.status_code == 204
        assert client.get(f"/api/projects/{pid}", headers=h_b).status_code == 403
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/yjs/{room}?token={tok_b}"):
                pass
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/projects/{pid}?token={tok_b}"):
                pass


def test_expired_revoked_declined_ownership_transfer_and_rate_limit(monkeypatch):
    """Covers TEST H expiration, resend/revoke/decline, ownership transfer, and invite rate limiting."""
    private_key, issuer = _setup_jwks(monkeypatch)

    with TestClient(app) as client:
        _, h_a, user_a = _mint_user(client, private_key, issuer, "towner")
        _, h_b, user_b = _mint_user(client, private_key, issuer, "tadmin")
        _, h_c, user_c = _mint_user(client, private_key, issuer, "tedit")

        pid = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": f"OwnerFlow_{uuid.uuid4().hex[:6]}", "programming_language": "Python"},
        ).json()["id"]

        # Invite User C -> User C declines -> cannot accept afterwards
        inv_c = client.post(
            f"/api/projects/{pid}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "editor", "project_id": pid},
        ).json()
        dec = client.post(f"/api/invitations/{inv_c['id']}/decline", headers=h_c)
        assert dec.status_code == 200
        assert dec.json()["status"] == "declined"
        assert client.post(f"/api/invitations/{inv_c['id']}/accept", headers=h_c).status_code == 400

        # Invite User C again -> revoke via DELETE -> cannot accept afterwards
        inv_c2 = client.post(
            f"/api/projects/{pid}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "editor", "project_id": pid},
        ).json()
        rev = client.delete(f"/api/projects/{pid}/invitations/{inv_c2['id']}", headers=h_a)
        assert rev.status_code == 200
        assert rev.json()["status"] == "revoked"
        assert client.post(f"/api/invitations/{inv_c2['id']}/accept", headers=h_c).status_code == 400

        # TEST H (expired invitation) — force expires_at in DB to the past -> accept rejected as 400
        inv_exp = client.post(
            f"/api/projects/{pid}/invitations",
            headers=h_a,
            json={"email": user_c["email"], "role": "viewer", "project_id": pid},
        ).json()
        exp_token = _extract_raw_token(inv_exp["invite_url"])

        async def _expire_inv(session: AsyncSession):
            await session.execute(
                update(Invitation)
                .where(Invitation.id == uuid.UUID(inv_exp["id"]))
                .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
            )
            await session.commit()

        import asyncio
        asyncio.run(_run_db_query(_expire_inv))
        exp_acc = client.post(
            f"/api/invitations/{inv_exp['id']}/accept",
            headers=h_c,
            json={"token": exp_token},
        )
        assert exp_acc.status_code == 400

        # Resend issues new token & invalidates old token -> User B accepts as Admin
        inv_b = client.post(
            f"/api/projects/{pid}/invitations",
            headers=h_a,
            json={"email": user_b["email"], "role": "admin", "project_id": pid},
        ).json()
        old_tok_b = _extract_raw_token(inv_b["invite_url"])
        resent_b = client.post(
            f"/api/projects/{pid}/invitations/{inv_b['id']}/resend",
            headers=h_a,
        )
        assert resent_b.status_code == 200
        new_tok_b = _extract_raw_token(resent_b.json()["invite_url"])
        assert new_tok_b != old_tok_b
        assert (
            client.post(
                f"/api/invitations/{inv_b['id']}/accept",
                headers=h_b,
                json={"token": old_tok_b},
            ).status_code
            == 400
        )
        assert (
            client.post(
                f"/api/invitations/{inv_b['id']}/accept",
                headers=h_b,
                json={"token": new_tok_b},
            ).status_code
            == 200
        )

        # Admin User B cannot delete project or transfer ownership, but CAN list invitations
        assert client.get(f"/api/projects/{pid}/invitations", headers=h_b).status_code == 200
        assert client.delete(f"/api/projects/{pid}", headers=h_b).status_code == 403

        # Owner User A transfers ownership to User B -> User A becomes Admin, User B becomes Owner
        xfer = client.post(
            f"/api/projects/{pid}/transfer-ownership",
            headers=h_a,
            json={"new_owner_user_id": user_b["id"]},
        )
        assert xfer.status_code == 200, xfer.text
        assert xfer.json()["owner_id"] == user_b["id"]
        assert xfer.json()["user_role"] == "admin"

        # Former owner A can no longer delete the project; new owner B can!
        assert client.delete(f"/api/projects/{pid}", headers=h_a).status_code == 403
        assert client.delete(f"/api/projects/{pid}", headers=h_b).status_code == 204

        # Verify invitation rate limiting blocks burst creation above threshold
        monkeypatch.setattr(settings, "RATE_LIMIT_INVITE_PER_MINUTE", 2)
        p2 = client.post(
            "/api/projects",
            headers=h_a,
            json={"name": f"RateLim_{uuid.uuid4().hex[:6]}", "programming_language": "Python"},
        ).json()["id"]
        seen_429 = False
        for idx in range(5):
            resp = client.post(
                f"/api/projects/{p2}/invitations",
                headers=h_a,
                json={"email": f"rl{idx}_{uuid.uuid4().hex[:4]}@codesync.io", "role": "viewer", "project_id": p2},
            )
            if resp.status_code == 429:
                seen_429 = True
                assert resp.json()["error_code"] == "rate_limit_exceeded"
                break
        assert seen_429 is True
