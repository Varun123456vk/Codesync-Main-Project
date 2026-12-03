"""
Tests for Dynamic User Dashboard Isolation & GitHub Repository Integration:
1. User A vs User B project isolation & new user empty workspace
2. Zero predefined/demo projects & strict non-merging of distinct Supabase accounts by email
3. GitHub /user verification, full multi-page pagination (>100 repos), public-only vs repo scopes
4. PostgreSQL metadata persistence (without plaintext token storage) & returning-user reload
5. Cross-user authorization boundaries on GitHub repositories
6. Selective repository import preserving directory paths & commit SHA + duplicate import guard
7. Safe disconnect preserving imported CodeSync projects and files
8. Rate-limit and expired-token error handling
"""
import base64
import json
import time
import uuid

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.db.database import AsyncSessionLocal
from app.main import app
from app.models.github import GitHubConnection, GitHubRepository


def _setup_jwks(monkeypatch):
    issuer = "https://demo-project.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://demo-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "gh-test-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_jwt(private_key, issuer: str, prefix: str, email: str | None = None, sub: str | None = None) -> str:
    now = int(time.time())
    uid = sub or str(uuid.uuid4())
    actual_email = email or f"{prefix}_{uid[:8]}@codesync.io"
    return jwt.encode(
        {
            "sub": uid,
            "email": actual_email,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"{prefix.title()} User"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "gh-test-key"},
    )


class _MockGitHubAsyncClient:
    """Deterministic httpx.AsyncClient drop-in that verifies headers, scopes, and pagination."""

    def __init__(self, state: dict, *args, **kwargs):
        self.state = state

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url: str, headers: dict | None = None, params: dict | None = None):
        headers = headers or {}
        params = params or {}
        auth = headers.get("Authorization", "")
        token = auth.replace("Bearer ", "").strip()

        if self.state.get("force_rate_limit"):
            return httpx.Response(
                403,
                headers={"X-RateLimit-Remaining": "0"},
                json={"message": "API rate limit exceeded"},
            )

        if token == "expired-token":
            return httpx.Response(401, json={"message": "Bad credentials"})

        if url == "https://api.github.com/user":
            if token == "public-only-token":
                return httpx.Response(
                    200,
                    headers={"X-OAuth-Scopes": "read:user, user:email"},
                    json={
                        "id": 9001,
                        "login": "octo-public",
                        "name": "Octo Public",
                        "avatar_url": "https://avatars.githubusercontent.com/u/9001",
                    },
                )
            return httpx.Response(
                200,
                headers={"X-OAuth-Scopes": "read:user, user:email, repo"},
                json={
                    "id": 9002,
                    "login": "octo-full",
                    "name": "Octo Full",
                    "avatar_url": "https://avatars.githubusercontent.com/u/9002",
                },
            )

        if url == "https://api.github.com/user/repos":
            page = int(params.get("page", 1))
            vis = params.get("visibility", "all")

            # Build 103 synthetic repos on multi-page request so page 1 has 100 and page 2 has 3
            page1_items = []
            for idx in range(1, 100):
                page1_items.append(
                    {
                        "id": 50000 + idx,
                        "name": f"public-tool-{idx}",
                        "full_name": f"octo-full/public-tool-{idx}",
                        "description": f"Tool number {idx}",
                        "html_url": f"https://github.com/octo-full/public-tool-{idx}",
                        "clone_url": f"https://github.com/octo-full/public-tool-{idx}.git",
                        "default_branch": "main",
                        "language": "TypeScript" if idx % 2 == 0 else "Python",
                        "visibility": "public",
                        "private": False,
                        "fork": False,
                        "stargazers_count": idx,
                        "forks_count": idx % 5,
                        "pushed_at": "2026-11-28T10:00:00Z",
                        "updated_at": "2026-11-28T10:00:00Z",
                        "owner": {
                            "login": "octo-public" if token == "public-only-token" else "octo-full",
                            "type": "User",
                            "avatar_url": "https://avatars.githubusercontent.com/u/9002",
                        },
                    }
                )
            # Item 100 is an organization repo
            page1_items.append(
                {
                    "id": 50100,
                    "name": "org-shared-lib",
                    "full_name": "acme-org/org-shared-lib",
                    "description": "Shared organization package",
                    "html_url": "https://github.com/acme-org/org-shared-lib",
                    "clone_url": "https://github.com/acme-org/org-shared-lib.git",
                    "default_branch": "main",
                    "language": "JavaScript",
                    "visibility": "public",
                    "private": False,
                    "fork": False,
                    "stargazers_count": 42,
                    "forks_count": 7,
                    "pushed_at": "2026-11-29T12:00:00Z",
                    "updated_at": "2026-11-29T12:00:00Z",
                    "owner": {"login": "acme-org", "type": "Organization"},
                }
            )
            page2_items = [
                {
                    "id": 50101,
                    "name": "secret-engine",
                    "full_name": "octo-full/secret-engine",
                    "description": "Private sandbox engine",
                    "html_url": "https://github.com/octo-full/secret-engine",
                    "clone_url": "https://github.com/octo-full/secret-engine.git",
                    "default_branch": "main",
                    "language": "Python",
                    "visibility": "private",
                    "private": True,
                    "fork": False,
                    "stargazers_count": 10,
                    "forks_count": 1,
                    "pushed_at": "2026-11-30T09:00:00Z",
                    "updated_at": "2026-11-30T09:00:00Z",
                    "owner": {"login": "octo-full", "type": "User"},
                },
                {
                    "id": 50102,
                    "name": "page-two-public",
                    "full_name": "octo-full/page-two-public",
                    "description": "Repository from page 2",
                    "html_url": "https://github.com/octo-full/page-two-public",
                    "clone_url": "https://github.com/octo-full/page-two-public.git",
                    "default_branch": "main",
                    "language": "Go",
                    "visibility": "public",
                    "private": False,
                    "fork": False,
                    "stargazers_count": 3,
                    "forks_count": 0,
                    "pushed_at": "2026-11-27T08:00:00Z",
                    "updated_at": "2026-11-27T08:00:00Z",
                    "owner": {"login": "octo-public" if token == "public-only-token" else "octo-full", "type": "User"},
                },
            ]

            if page == 1:
                items = [r for r in page1_items if vis == "all" or not r["private"]]
                return httpx.Response(
                    200,
                    headers={"Link": '<https://api.github.com/user/repos?per_page=100&page=2>; rel="next"'},
                    json=items,
                )
            if page == 2:
                items = [r for r in page2_items if vis == "all" or not r["private"]]
                return httpx.Response(200, json=items)
            return httpx.Response(200, json=[])

        if url == "https://api.github.com/repos/octo-full/secret-engine":
            if token != "full-repo-token":
                return httpx.Response(404, json={"message": "Not Found"})
            return httpx.Response(200, json={"id": 50101, "full_name": "octo-full/secret-engine", "private": True})

        if url == "https://api.github.com/repos/octo-full/secret-engine/commits/main":
            return httpx.Response(
                200,
                json={
                    "sha": "deadbeef1234567890abcdef1234567890abcdef",
                    "commit": {"tree": {"sha": "tree-sha-1"}},
                },
            )

        if url == "https://api.github.com/repos/octo-full/secret-engine/git/trees/tree-sha-1":
            return httpx.Response(
                200,
                json={
                    "tree": [
                        {"type": "blob", "path": "src/main.py", "size": 32, "sha": "blob-main"},
                        {"type": "blob", "path": "src/nested/helper.py", "size": 24, "sha": "blob-helper"},
                        {"type": "blob", "path": "../escape.txt", "size": 10, "sha": "blob-bad"},
                        {"type": "blob", "path": "assets/logo.png", "size": 1200, "sha": "blob-bin"},
                    ]
                },
            )

        if url.endswith("/git/blobs/blob-main"):
            raw = base64.b64encode(b"print('from secret-engine')\n").decode()
            return httpx.Response(200, json={"encoding": "base64", "content": raw})

        if url.endswith("/git/blobs/blob-helper"):
            raw = base64.b64encode(b"def add(a, b): return a + b\n").decode()
            return httpx.Response(200, json={"encoding": "base64", "content": raw})

        return httpx.Response(404, json={"message": f"Unhandled mock URL: {url}"})


@pytest.mark.asyncio
async def test_user_project_isolation_empty_state_and_no_email_merge(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    tok_a = _mint_jwt(private_key, issuer, "usera")
    tok_b = _mint_jwt(private_key, issuer, "userb")
    tok_c = _mint_jwt(private_key, issuer, "userc")

    shared_email = f"distinct_{uuid.uuid4().hex[:6]}@codesync.io"
    tok_sub1 = _mint_jwt(private_key, issuer, "subone", email=shared_email)
    tok_sub2 = _mint_jwt(private_key, issuer, "subtwo", email=shared_email)

    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}
    h_c = {"Authorization": f"Bearer {tok_c}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. New user C sees completely empty projects & stats (no demo projects)
        c_projects = await client.get("/api/projects", headers=h_c)
        assert c_projects.status_code == 200
        assert c_projects.json() == []

        c_team = await client.get("/api/workspace/team", headers=h_c)
        assert c_team.status_code == 200
        assert c_team.json()["total_projects_count"] == 0
        assert c_team.json()["members"] == []

        c_gh = await client.get("/api/integrations/github/status", headers=h_c)
        assert c_gh.status_code == 200
        assert c_gh.json()["connected"] is False
        assert c_gh.json()["repository_count"] == 0

        # 2. User A creates 3 projects; User B creates 1 project
        created_a_ids = []
        for idx in range(3):
            res = await client.post(
                "/api/projects",
                headers=h_a,
                json={"name": f"UserA_Proj_{idx}_{uuid.uuid4().hex[:4]}", "visibility": "private"},
            )
            assert res.status_code == 201
            created_a_ids.append(res.json()["id"])

        res_b = await client.post(
            "/api/projects",
            headers=h_b,
            json={"name": f"UserB_Only_{uuid.uuid4().hex[:4]}", "visibility": "private"},
        )
        assert res_b.status_code == 201
        b_id = res_b.json()["id"]

        list_a = (await client.get("/api/projects", headers=h_a)).json()
        list_b = (await client.get("/api/projects", headers=h_b)).json()
        demo_names = {"E-Commerce Platform", "Student Management System", "Portfolio Website", "Data Analytics Dashboard"}

        assert len(list_a) == 3
        assert {p["id"] for p in list_a} == set(created_a_ids)
        assert not (demo_names & {p["name"] for p in list_a})

        assert len(list_b) == 1
        assert list_b[0]["id"] == b_id
        assert (await client.get(f"/api/projects/{created_a_ids[0]}", headers=h_b)).status_code == 403

        # 3. Distinct Supabase accounts with the same email are NOT automatically merged
        assert (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok_sub1}"})).status_code == 200
        conflict = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok_sub2}"})
        assert conflict.status_code == 409

        # Cleanup created test projects
        for pid in created_a_ids:
            await client.delete(f"/api/projects/{pid}", headers=h_a)
        await client.delete(f"/api/projects/{b_id}", headers=h_b)


@pytest.mark.asyncio
async def test_github_sync_pagination_scopes_import_isolation_and_disconnect(monkeypatch):
    private_key, issuer = _setup_jwks(monkeypatch)
    tok_gh_owner = _mint_jwt(private_key, issuer, "ghowner")
    tok_other = _mint_jwt(private_key, issuer, "otheruser")

    h_owner = {"Authorization": f"Bearer {tok_gh_owner}"}
    h_other = {"Authorization": f"Bearer {tok_other}"}

    mock_state = {"force_rate_limit": False}
    monkeypatch.setattr(
        "app.integrations.github_service.httpx.AsyncClient",
        lambda *args, **kwargs: _MockGitHubAsyncClient(mock_state, *args, **kwargs),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Expired GitHub token rejected cleanly
        exp_sync = await client.post(
            "/api/integrations/github/sync",
            headers=h_owner,
            json={"provider_token": "expired-token"},
        )
        assert exp_sync.status_code == 401

        # 2. Rate limit error propagates HTTP 429 cleanly
        mock_state["force_rate_limit"] = True
        rl_sync = await client.post(
            "/api/integrations/github/sync",
            headers=h_owner,
            json={"provider_token": "public-only-token"},
        )
        assert rl_sync.status_code == 429
        mock_state["force_rate_limit"] = False

        # 3. Public-only scope skips private repos & reports private_repo_access=False
        pub_sync = await client.post(
            "/api/integrations/github/sync",
            headers=h_owner,
            json={"provider_token": "public-only-token"},
        )
        assert pub_sync.status_code == 200, pub_sync.text
        pub_data = pub_sync.json()
        assert pub_data["connection"]["github_login"] == "octo-public"
        assert pub_data["connection"]["private_repo_access"] is False
        # 99 owner public + 1 org public + 1 page-2 public = 101 repos (multi-page!)
        assert pub_data["total_count"] == 101
        assert pub_data["private_count"] == 0
        assert all(not r["is_private"] for r in pub_data["repositories"])

        # 4. Full repo scope fetches BOTH multi-page public + private repos (102 total)
        full_sync = await client.post(
            "/api/integrations/github/sync",
            headers=h_owner,
            json={"provider_token": "full-repo-token"},
        )
        assert full_sync.status_code == 200, full_sync.text
        full_data = full_sync.json()
        assert full_data["connection"]["github_login"] == "octo-full"
        assert full_data["connection"]["private_repo_access"] is True
        assert full_data["total_count"] == 102
        assert full_data["private_count"] == 1
        org_repo = next(r for r in full_data["repositories"] if r["github_repository_id"] == 50100)
        assert org_repo["relationship_type"] == "organization_member"
        secret_repo = next(r for r in full_data["repositories"] if r["github_repository_id"] == 50101)
        assert secret_repo["is_private"] is True

        # 5. Verify plaintext token is NEVER stored anywhere in PostgreSQL tables
        async with AsyncSessionLocal() as db:
            conns = (await db.execute(select(GitHubConnection))).scalars().all()
            repos = (await db.execute(select(GitHubRepository))).scalars().all()
            assert len(conns) >= 1
            assert len(repos) >= 102
            for c in conns:
                assert "full-repo-token" not in str(c.__dict__)
                assert "public-only-token" not in str(c.__dict__)

        # 6. Returning user loads synced repositories and status without re-syncing
        ret_status = (await client.get("/api/integrations/github/status", headers=h_owner)).json()
        assert ret_status["connected"] is True
        assert ret_status["repository_count"] == 102
        ret_repos = (await client.get("/api/integrations/github/repositories", headers=h_owner)).json()
        assert len(ret_repos) == 102

        # 7. Other user cannot see or import owner's GitHub repositories
        other_repos = (await client.get("/api/integrations/github/repositories", headers=h_other)).json()
        assert other_repos == []
        unauth_imp = await client.post(
            f"/api/integrations/github/repositories/{secret_repo['id']}/import",
            headers=h_other,
            json={"provider_token": "full-repo-token"},
        )
        assert unauth_imp.status_code == 404

        # 8. Private repo import without token is rejected cleanly; with token succeeds & preserves folder structure
        no_tok_imp = await client.post(
            f"/api/integrations/github/repositories/{secret_repo['id']}/import",
            headers=h_owner,
        )
        assert no_tok_imp.status_code == 403

        imp_res = await client.post(
            f"/api/integrations/github/repositories/{secret_repo['id']}/import",
            headers=h_owner,
            json={"provider_token": "full-repo-token"},
        )
        assert imp_res.status_code == 201, imp_res.text
        imp_payload = imp_res.json()
        imported_pid = imp_payload["project"]["id"]
        assert imp_payload["project"]["source_type"] == "github"
        assert imp_payload["project"]["github_repository_id"] == 50101
        assert imp_payload["project"]["imported_commit_sha"] == "deadbeef1234567890abcdef1234567890abcdef"
        assert imp_payload["imported_files_count"] == 2
        assert imp_payload["skipped_files_count"] == 2  # ../escape.txt + logo.png skipped

        files = (await client.get(f"/api/projects/{imported_pid}/files", headers=h_owner)).json()
        paths = {f["path"] for f in files}
        assert paths == {"src/main.py", "src/nested/helper.py"}

        # 9. Duplicate import returns HTTP 409 Conflict with existing_project_id
        dup_res = await client.post(
            f"/api/integrations/github/repositories/{secret_repo['id']}/import",
            headers=h_owner,
            json={"provider_token": "full-repo-token"},
        )
        assert dup_res.status_code == 409
        assert dup_res.json()["detail"]["existing_project_id"] == imported_pid

        # 10. Disconnect clears GitHub connection & cached repos while PRESERVING imported CodeSync project
        disc_res = await client.delete("/api/integrations/github/connection", headers=h_owner)
        assert disc_res.status_code == 200
        assert disc_res.json()["connected"] is False
        assert (await client.get("/api/integrations/github/repositories", headers=h_owner)).json() == []

        preserved_proj = await client.get(f"/api/projects/{imported_pid}", headers=h_owner)
        assert preserved_proj.status_code == 200
        assert preserved_proj.json()["name"] == "secret-engine"

        # Cleanup imported test project
        await client.delete(f"/api/projects/{imported_pid}", headers=h_owner)
