"""
Project File Storage Service:
- Stores binary assets & large artifacts cleanly on filesystem under storage/projects/{project_id}/
- Materializes & keeps synchronized sandboxed project workspaces under storage/workspaces/{project_id}/
- Enforces strict path traversal containment inside project storage roots.
"""
import hashlib
import mimetypes
import shutil
from pathlib import Path
from typing import Iterable, Optional
from uuid import UUID

BACKEND_DIR = Path(__file__).resolve().parents[2]
STORAGE_ROOT = BACKEND_DIR / "storage"
PROJECTS_BLOB_ROOT = STORAGE_ROOT / "projects"
WORKSPACES_ROOT = STORAGE_ROOT / "workspaces"


def _ensure_within(base: Path, target: Path) -> Path:
    resolved_base = base.resolve()
    resolved_target = target.resolve()
    if resolved_target != resolved_base and not str(resolved_target).startswith(
        str(resolved_base) + "/"
    ) and not str(resolved_target).startswith(str(resolved_base) + "\\"):
        raise ValueError(f"Path escapes storage root: {target}")
    return resolved_target


def guess_mime_type(path: str) -> str:
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def compute_bytes_sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save_binary_asset(project_id: UUID | str, rel_path: str, data: bytes) -> str:
    """Persist binary/large asset under storage/projects/{project_id}/blobs/{rel_path}."""
    proj_dir = (PROJECTS_BLOB_ROOT / str(project_id) / "blobs").resolve()
    proj_dir.mkdir(parents=True, exist_ok=True)
    clean_rel = rel_path.strip().replace("\\", "/").lstrip("/")
    target = _ensure_within(proj_dir, proj_dir / clean_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    rel_key = str(target.relative_to(STORAGE_ROOT.resolve())).replace("\\", "/")
    return rel_key


def read_binary_asset(storage_path: Optional[str]) -> Optional[bytes]:
    if not storage_path:
        return None
    target = _ensure_within(STORAGE_ROOT, STORAGE_ROOT / storage_path)
    if not target.is_file():
        return None
    return target.read_bytes()


def rename_stored_asset(
    project_id: UUID | str, old_storage_path: Optional[str], new_rel_path: str
) -> Optional[str]:
    if not old_storage_path:
        return None
    old_target = _ensure_within(STORAGE_ROOT, STORAGE_ROOT / old_storage_path)
    if not old_target.is_file():
        return None
    data = old_target.read_bytes()
    new_key = save_binary_asset(project_id, new_rel_path, data)
    try:
        old_target.unlink()
    except OSError:
        pass
    return new_key


def delete_stored_asset(storage_path: Optional[str]) -> None:
    if not storage_path:
        return
    try:
        target = _ensure_within(STORAGE_ROOT, STORAGE_ROOT / storage_path)
        if target.is_file():
            target.unlink()
    except Exception:
        pass


def get_workspace_dir(project_id: UUID | str) -> Path:
    ws = (WORKSPACES_ROOT / str(project_id)).resolve()
    ws.mkdir(parents=True, exist_ok=True)
    return ws


def sync_project_workspace(project_id: UUID | str, files: Iterable) -> Path:
    """
    Materialize the full current PostgreSQL file tree (text, binary, folder) into
    storage/workspaces/{project_id} cleanly without leaving deleted stale files.
    """
    ws_dir = get_workspace_dir(project_id)
    keep_paths: set[Path] = {ws_dir}

    file_list = list(files)
    # Create explicit folders first
    for f in file_list:
        ftype = getattr(f, "file_type", "text") or "text"
        rel = (getattr(f, "path", "") or "").strip().replace("\\", "/").strip("/")
        if not rel:
            continue
        if ftype == "folder":
            folder_target = _ensure_within(ws_dir, ws_dir / rel)
            folder_target.mkdir(parents=True, exist_ok=True)
            keep_paths.add(folder_target)

    for f in file_list:
        ftype = getattr(f, "file_type", "text") or "text"
        rel = (getattr(f, "path", "") or "").strip().replace("\\", "/").strip("/")
        if not rel or ftype == "folder":
            continue
        target = _ensure_within(ws_dir, ws_dir / rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Keep parent chain
        cur = target.parent
        while cur != ws_dir and cur not in keep_paths:
            keep_paths.add(cur)
            cur = cur.parent
        keep_paths.add(target)

        if ftype == "binary":
            raw = read_binary_asset(getattr(f, "storage_path", None))
            if raw is not None:
                if not target.exists() or target.read_bytes() != raw:
                    target.write_bytes(raw)
        else:
            text_val = getattr(f, "content", "") or ""
            encoded = text_val.encode("utf-8")
            if not target.exists() or target.read_bytes() != encoded:
                target.write_bytes(encoded)

    # Remove stale files no longer in DB (excluding node_modules / .venv / __pycache__ created by runner)
    protected_top = {"node_modules", "__pycache__", ".pytest_cache"}
    for existing in sorted(ws_dir.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        try:
            rel_parts = existing.relative_to(ws_dir).parts
        except ValueError:
            continue
        if any(part in protected_top for part in rel_parts):
            continue
        if existing not in keep_paths:
            if existing.is_file() or existing.is_symlink():
                existing.unlink(missing_ok=True)
            elif existing.is_dir():
                try:
                    existing.rmdir()
                except OSError:
                    pass
    return ws_dir


def cleanup_project_storage(project_id: UUID | str) -> None:
    for base in (PROJECTS_BLOB_ROOT / str(project_id), WORKSPACES_ROOT / str(project_id)):
        try:
            if base.exists():
                shutil.rmtree(base, ignore_errors=True)
        except Exception:
            pass
