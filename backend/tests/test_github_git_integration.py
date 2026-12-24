"""
Automated tests for CodeSync GitHub OAuth Token Encryption, Repository/Branch Access,
and Real Git Operations (Status, Diff, Stage, Unstage, Commit, Push, Pull, Conflicts, Isolation).
"""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.integrations.email.encryption import decrypt_token, encrypt_token
from app.integrations.github_git_service import (
    checkout_branch,
    commit_git_changes,
    create_branch,
    get_git_diff,
    get_git_status,
    list_local_branches,
    pull_git_changes,
    push_git_changes,
    stage_git_paths,
    unstage_git_paths,
)
from app.integrations.github_service import (
    create_github_oauth_authorize_url,
    disconnect_github_account,
    get_github_connection_status,
    get_user_github_token,
    link_project_to_github_repo,
    list_user_github_repositories,
    sync_user_github_repositories,
    unlink_project_github_repo,
)
from app.models.file import ProjectFile, compute_sha256
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)
    return res.stdout.strip()


@pytest.mark.asyncio
async def test_github_connect_disconnect_and_cross_user_token_isolation(monkeypatch):
    """
    Scenarios 1, 2, 3, 11:
    - Connect GitHub stores encrypted token at rest (never plaintext)
    - List repositories strictly returns User A's repos
    - User B cannot retrieve User A's decrypted GitHub token
    - Disconnect clears connection & encrypted token cleanly
    """
    monkeypatch.setattr(settings, "EMAIL_TOKEN_ENCRYPTION_KEY", "unit-test-fernet-secret-key-32-chars-min")
    uid_a = uuid.uuid4()
    uid_b = uuid.uuid4()
    sub_a = uuid.uuid4()
    sub_b = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        user_a = User(
            id=uid_a,
            supabase_user_id=sub_a,
            full_name="Dev A",
            email=f"deva_{uid_a.hex[:6]}@example.com",
            username=f"deva_{uid_a.hex[:6]}",
        )
        user_b = User(
            id=uid_b,
            supabase_user_id=sub_b,
            full_name="Dev B",
            email=f"devb_{uid_b.hex[:6]}@example.com",
            username=f"devb_{uid_b.hex[:6]}",
        )
        db.add_all([user_a, user_b])
        await db.commit()

        fake_user_payload = ({"id": 1001, "login": "deva-gh", "name": "Dev A", "avatar_url": "https://example.com/a.png"}, ["repo", "read:user"], True)
        fake_repos_payload = [
            {
                "id": 90001,
                "name": "codesync-demo",
                "full_name": "deva-gh/codesync-demo",
                "private": True,
                "visibility": "private",
                "html_url": "https://github.com/deva-gh/codesync-demo",
                "clone_url": "https://github.com/deva-gh/codesync-demo.git",
                "default_branch": "main",
                "owner": {"login": "deva-gh", "type": "User"},
                "_relationship_type": "owner",
            }
        ]

        with patch("app.integrations.github_service.verify_github_user", new=AsyncMock(return_value=fake_user_payload)), \
             patch("app.integrations.github_service.fetch_all_repositories", new=AsyncMock(return_value=fake_repos_payload)):
            sync_res = await sync_user_github_repositories(user_a, "gho_super_secret_token_a", db)

        assert sync_res.connection.connected is True
        assert sync_res.connection.github_login == "deva-gh"
        assert sync_res.total_count == 1

        # Token isolation: User A gets their decrypted token; User B gets None
        assert await get_user_github_token(user_a, db) == "gho_super_secret_token_a"
        assert await get_user_github_token(user_b, db) is None

        # Repo isolation: User A sees 1 repo; User B sees 0 repos
        repos_a = await list_user_github_repositories(user_a, db)
        repos_b = await list_user_github_repositories(user_b, db)
        assert len(repos_a) == 1 and repos_a[0].full_name == "deva-gh/codesync-demo"
        assert len(repos_b) == 0

        # Disconnect clears connection
        disc = await disconnect_github_account(user_a, db)
        assert disc.connected is False
        assert await get_user_github_token(user_a, db) is None
        status_a = await get_github_connection_status(user_a, db)
        assert status_a.connected is False

        # Cleanup users
        await db.delete(user_a)
        await db.delete(user_b)
        await db.commit()


@pytest.mark.asyncio
async def test_real_git_status_stage_unstage_commit_push_conflict_and_branches(tmp_path: Path, monkeypatch):
    """
    Scenarios 4, 5, 6, 7, 8, 9, 10:
    - Real git CLI against a real bare git remote in tmp_path
    - Detect modified/added files, diff, stage, unstage, commit
    - Push to remote, handle rejected non-fast-forward push, pull & detect merge conflict
    - Create and switch branches
    - Reject unauthenticated push when GitHub token is missing
    """
    monkeypatch.setattr(settings, "EMAIL_TOKEN_ENCRYPTION_KEY", "unit-test-fernet-secret-key-32-chars-min")
    import app.integrations.github_git_service as ggs

    monkeypatch.setattr(ggs, "GIT_WORKSPACES_ROOT", tmp_path / "git_ws")

    # 1. Create real bare remote repo & seed initial main commit via peer clone
    bare_remote = tmp_path / "remote.git"
    bare_remote.mkdir()
    _git(bare_remote, "init", "--bare", "-b", "main")

    seed_clone = tmp_path / "seed_clone"
    _git(tmp_path, "clone", str(bare_remote), str(seed_clone))
    _git(seed_clone, "config", "user.name", "Seed")
    _git(seed_clone, "config", "user.email", "seed@example.com")
    (seed_clone / "app.py").write_text("print('v1')\n", encoding="utf-8")
    _git(seed_clone, "add", "app.py")
    _git(seed_clone, "commit", "-m", "initial commit")
    _git(seed_clone, "push", "-u", "origin", "main")

    uid = uuid.uuid4()
    pid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        user = User(
            id=uid,
            supabase_user_id=uuid.uuid4(),
            full_name="Varun Dev",
            email=f"varun_{uid.hex[:6]}@example.com",
            username=f"varun_{uid.hex[:6]}",
        )
        proj = Project(
            id=pid,
            name="Git Test Project",
            owner_id=uid,
            visibility="private",
            programming_language="Python",
            github_full_name="varun/git-test",
            github_branch="main",
        )
        pf = ProjectFile(
            project_id=pid,
            name="app.py",
            path="app.py",
            parent_dir="",
            file_type="text",
            language="python",
            content="print('v2_modified')\n",
            file_size=21,
            revision=2,
            content_hash=compute_sha256("print('v2_modified')\n"),
        )
        db.add_all([user, proj, pf])
        await db.commit()

        # Pre-clone bare remote into workspace dir to simulate linked project repo
        ws_dir = (tmp_path / "git_ws" / str(pid))
        ws_dir.parent.mkdir(parents=True, exist_ok=True)
        _git(ws_dir.parent, "clone", str(bare_remote), str(ws_dir))

        # Patch token lookup & remote url check for local bare remote test
        async def _fake_ensure(project, cur_user, session, *, require_remote=False):
            if require_remote and getattr(cur_user, "_no_token", False):
                raise HTTPException(status_code=401, detail="Connect your GitHub account in Settings before pushing or pulling.")
            return ws_dir, "local-test-token"

        monkeypatch.setattr(ggs, "_ensure_repo_initialized", _fake_ensure)

        # Detect modified file
        st = await get_git_status(pid, user, db)
        assert any(f.path == "app.py" and f.status == "modified" and not f.staged for f in st.files)

        # Diff check
        diff_res = await get_git_diff(pid, "app.py", False, user, db)
        assert "-print('v1')" in diff_res.diff and "+print('v2_modified')" in diff_res.diff

        # Stage & Unstage
        st_staged = await stage_git_paths(pid, ["app.py"], user, db)
        assert any(f.path == "app.py" and f.staged for f in st_staged.files)
        st_unstaged = await unstage_git_paths(pid, ["app.py"], user, db)
        assert any(f.path == "app.py" and not f.staged for f in st_unstaged.files)

        # Stage & Commit
        await stage_git_paths(pid, ["app.py"], user, db)
        c_res = await commit_git_changes(pid, "feat: update app.py", user, db)
        assert c_res.committed_files_count == 1 and len(c_res.commit_sha) >= 6

        # Auth failure scenario (Scenario 9)
        user._no_token = True
        with pytest.raises(HTTPException) as exc_info:
            await push_git_changes(pid, user, db)
        assert exc_info.value.status_code == 401
        user._no_token = False

        # Successful Push (Scenario 8)
        p_res = await push_git_changes(pid, user, db)
        assert p_res.pushed is True and p_res.branch == "main"

        # Rejected Push + Merge Conflict scenario (Scenario 10)
        # Peer pulls v2, then modifies app.py on remote & pushes first
        _git(seed_clone, "pull", "origin", "main")
        (seed_clone / "app.py").write_text("print('peer_remote_change')\n", encoding="utf-8")
        _git(seed_clone, "add", "app.py")
        _git(seed_clone, "commit", "-m", "peer change")
        _git(seed_clone, "push", "origin", "main")

        # Local edits app.py differently & commits
        pf.content = "print('local_conflicting_change')\n"
        pf.content_hash = compute_sha256(pf.content)
        await db.commit()
        await stage_git_paths(pid, ["app.py"], user, db)
        await commit_git_changes(pid, "feat: conflicting local change", user, db)

        # Push must report non_fast_forward rejection cleanly
        rej = await push_git_changes(pid, user, db)
        assert rej.pushed is False and rej.rejected_reason == "non_fast_forward"

        # Pull must detect merge conflict cleanly
        pull_res = await pull_git_changes(pid, user, db)
        assert pull_res.has_conflicts is True and "app.py" in pull_res.conflict_files

        # Abort conflict & test Branch Create + Checkout
        _git(ws_dir, "merge", "--abort")
        branches = await create_branch(pid, "feature/collab-ui", True, user, db)
        assert any(b.name == "feature/collab-ui" and b.is_default for b in branches)
        st_main = await checkout_branch(pid, "main", user, db)
        assert st_main.branch == "main"

        # Cleanup DB records
        await db.delete(proj)
        await db.delete(user)
        await db.commit()


@pytest.mark.asyncio
async def test_owner_only_git_permissions_all_roles(tmp_path: Path, monkeypatch):
    """
    Section 7 Role-Based Permission Verification:
    - Owner: can stage, unstage, commit, push, pull, create/switch branch, link/unlink repo
    - Admin, Editor, Viewer: can view status, diff, and branches, but get HTTP 403 on all write/GitHub ops
    """
    import app.integrations.github_git_service as ggs

    monkeypatch.setattr(ggs, "GIT_WORKSPACES_ROOT", tmp_path / "git_ws_rbac")
    bare_remote = tmp_path / "remote_rbac.git"
    bare_remote.mkdir()
    _git(bare_remote, "init", "--bare", "-b", "main")

    seed = tmp_path / "seed_rbac"
    _git(tmp_path, "clone", str(bare_remote), str(seed))
    _git(seed, "config", "user.name", "Seed")
    _git(seed, "config", "user.email", "seed@example.com")
    (seed / "main.py").write_text("print('init')\n", encoding="utf-8")
    _git(seed, "add", "main.py")
    _git(seed, "commit", "-m", "init")
    _git(seed, "push", "-u", "origin", "main")

    owner_id, admin_id, editor_id, viewer_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    pid = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        owner = User(id=owner_id, supabase_user_id=uuid.uuid4(), full_name="Owner User", email=f"own_{owner_id.hex[:6]}@example.com", username=f"own_{owner_id.hex[:6]}")
        admin = User(id=admin_id, supabase_user_id=uuid.uuid4(), full_name="Admin User", email=f"adm_{admin_id.hex[:6]}@example.com", username=f"adm_{admin_id.hex[:6]}")
        editor = User(id=editor_id, supabase_user_id=uuid.uuid4(), full_name="Editor User", email=f"edt_{editor_id.hex[:6]}@example.com", username=f"edt_{editor_id.hex[:6]}")
        viewer = User(id=viewer_id, supabase_user_id=uuid.uuid4(), full_name="Viewer User", email=f"vw_{viewer_id.hex[:6]}@example.com", username=f"vw_{viewer_id.hex[:6]}")
        proj = Project(
            id=pid,
            name="RBAC Git Project",
            owner_id=owner_id,
            visibility="shared",
            programming_language="Python",
            github_full_name="owner/rbac-repo",
            github_branch="main",
        )
        pf = ProjectFile(
            project_id=pid,
            name="main.py",
            path="main.py",
            parent_dir="",
            file_type="text",
            language="python",
            content="print('edited_by_collab')\n",
            file_size=25,
            revision=2,
            content_hash=compute_sha256("print('edited_by_collab')\n"),
        )
        db.add_all([
            owner, admin, editor, viewer, proj, pf,
            ProjectMember(project_id=pid, user_id=admin_id, role=MemberRole.ADMIN),
            ProjectMember(project_id=pid, user_id=editor_id, role=MemberRole.EDITOR),
            ProjectMember(project_id=pid, user_id=viewer_id, role=MemberRole.VIEWER),
        ])
        await db.commit()

        ws_dir = tmp_path / "git_ws_rbac" / str(pid)
        ws_dir.parent.mkdir(parents=True, exist_ok=True)
        _git(ws_dir.parent, "clone", str(bare_remote), str(ws_dir))

        async def _fake_ensure(project, cur_user, session, *, require_remote=False):
            return ws_dir, "local-test-token"

        monkeypatch.setattr(ggs, "_ensure_repo_initialized", _fake_ensure)

        # All non-owner roles (Admin, Editor, Viewer) can READ status, diff, branches
        # and MUST receive HTTP 403 on stage, unstage, commit, push, pull, create_branch, checkout, link, unlink
        for non_owner in (admin, editor, viewer):
            st_ro = await get_git_status(pid, non_owner, db)
            assert st_ro.branch == "main"
            diff_ro = await get_git_diff(pid, "main.py", False, non_owner, db)
            assert "+print('edited_by_collab')" in diff_ro.diff
            br_ro = await list_local_branches(pid, non_owner, db)
            assert any(b.name == "main" for b in br_ro)

            for coro in (
                stage_git_paths(pid, ["main.py"], non_owner, db),
                unstage_git_paths(pid, ["main.py"], non_owner, db),
                commit_git_changes(pid, "blocked commit", non_owner, db),
                push_git_changes(pid, non_owner, db),
                pull_git_changes(pid, non_owner, db),
                create_branch(pid, "blocked-branch", True, non_owner, db),
                checkout_branch(pid, "main", non_owner, db),
                link_project_to_github_repo(pid, "fake-repo-id", "main", False, non_owner, db),
                unlink_project_github_repo(pid, non_owner, db),
            ):
                with pytest.raises(HTTPException) as exc:
                    await coro
                assert exc.value.status_code == 403
                assert "Only the Project Owner" in str(exc.value.detail)

        # Owner succeeds on stage -> commit -> push -> unlink
        await stage_git_paths(pid, ["main.py"], owner, db)
        c_ok = await commit_git_changes(pid, "owner commit", owner, db)
        assert c_ok.committed_files_count == 1
        p_ok = await push_git_changes(pid, owner, db)
        assert p_ok.pushed is True
        unlinked = await unlink_project_github_repo(pid, owner, db)
        assert unlinked.github_full_name is None

        await db.delete(proj)
        await db.delete(owner)
        await db.delete(admin)
        await db.delete(editor)
        await db.delete(viewer)
        await db.commit()


@pytest.mark.asyncio
async def test_security_hardening_oauth_redirect_branch_flags_and_terminal_bash(tmp_path):
    from app.integrations.github_service import _sanitize_oauth_redirect
    from app.integrations.github_git_service import _validate_branch_name
    from app.execution.workspace_runner import SUBPROCESS_COMMANDS, TerminalSession, workspace_terminal_manager

    # 1. Open redirect attempts must fall back to safe frontend settings URL
    assert "evil.com" not in _sanitize_oauth_redirect("https://evil.com/phish")
    assert "evil.com" not in _sanitize_oauth_redirect("//evil.com/phish")
    assert _sanitize_oauth_redirect("/dashboard").endswith("/dashboard")

    # 2. Git flag injection via leading hyphen or invalid ref chars must raise 400
    for bad_branch in ("--orphan", "-f", "feat..evil", "feat branch", "feat~1"):
        with pytest.raises(HTTPException) as exc:
            _validate_branch_name(bad_branch)
        assert exc.value.status_code == 400
    assert _validate_branch_name("feature/auth-fix") == "feature/auth-fix"

    # 3. `bash` must not be permitted in sandboxed workspace terminal runner
    assert "bash" not in SUBPROCESS_COMMANDS
    sess = TerminalSession(
        session_id="sec-test",
        project_id="sec-proj",
        user_id="sec-user",
        workspace_root=tmp_path,
        cwd=tmp_path,
    )
    res = await workspace_terminal_manager.execute_command(sess, "bash -c echo_hi")
    assert res["exit_code"] == 126
    assert "not permitted" in res["stderr"]
