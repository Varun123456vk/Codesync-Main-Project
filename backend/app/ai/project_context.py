"""
Per-Project, Per-User AI Development Context & Controlled Retrieval.
Strictly isolates memory by (project_id, user_id) so context never leaks across
projects or users.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.core.config import settings

EXCLUDED_DIR_PARTS = {
    "node_modules",
    "dist",
    "build",
    ".git",
    "__pycache__",
    ".pytest_cache",
    "venv",
    ".venv",
    ".next",
    "coverage",
    ".mypy_cache",
}

EXCLUDED_SECRET_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.staging",
    "id_rsa",
    "id_ed25519",
}

EXCLUDED_EXTENSIONS = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".sqlite",
    ".db",
    ".pyc",
    ".pyo",
    ".exe",
    ".dll",
    ".so",
    ".zip",
    ".tar",
    ".gz",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
}

SECRET_VALUE_RE = re.compile(
    r"(?i)(api[_-]?key|secret|password|passwd|token|private[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]"
)


def is_excluded_ai_path(path: str) -> bool:
    """Return True if a path is sensitive (.env/secrets), build output, or vendor directory."""
    norm = (path or "").strip().replace("\\", "/").lstrip("/")
    if not norm:
        return True
    parts = [p.lower() for p in PurePosixPath(norm).parts]
    if any(p in EXCLUDED_DIR_PARTS for p in parts):
        return True
    fname = parts[-1]
    if fname != ".env.example" and (fname in EXCLUDED_SECRET_FILES or fname.startswith(".env.")):
        return True
    ext = PurePosixPath(fname).suffix.lower()
    if ext in EXCLUDED_EXTENSIONS:
        return True
    return False


def redact_secrets_for_ai(text: str) -> str:
    """Scrub accidental inline secret literals before sending context to an LLM."""
    if not text:
        return ""
    return SECRET_VALUE_RE.sub(r"\1=[REDACTED]", text)


@dataclass
class PendingProposal:
    proposal_id: str
    action: str  # create_file | update_file | delete_file | rename_file | run_command | install_deps
    path: str
    content: Optional[str] = None
    expected_hash: Optional[str] = None
    summary: str = ""
    status: str = "pending"  # pending | approved | rejected
    diff_preview: Optional[str] = None
    command: Optional[str] = None
    new_path: Optional[str] = None


@dataclass
class AiFileChangeRecord:
    change_id: str
    path: str
    action: str  # created | updated | deleted | renamed
    previous_content: Optional[str] = None
    previous_path: Optional[str] = None
    diff_preview: str = ""
    reverted: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ProjectAiContext:
    project_id: str
    user_id: str
    stage: str = "idle"
    requirements: str = ""
    plan_markdown: str = ""
    tech_stack: List[str] = field(default_factory=list)
    implemented_files: List[str] = field(default_factory=list)
    pending_tasks: List[str] = field(default_factory=list)
    last_errors: List[str] = field(default_factory=list)
    terminal_logs: List[Dict[str, Any]] = field(default_factory=list)
    file_changes: List[AiFileChangeRecord] = field(default_factory=list)
    conversation: List[Dict[str, str]] = field(default_factory=list)
    pending_proposals: Dict[str, PendingProposal] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


_contexts: Dict[Tuple[str, str], ProjectAiContext] = {}


def get_project_ai_context(project_id: str, user_id: str) -> ProjectAiContext:
    key = (str(project_id), str(user_id))
    if key not in _contexts:
        _contexts[key] = ProjectAiContext(project_id=str(project_id), user_id=str(user_id))
    return _contexts[key]


def analyze_project_architecture(
    files: List[Dict[str, Any]],
    file_contents: Dict[str, str],
) -> Dict[str, Any]:
    """Detect frameworks, dependencies, API endpoints, models, and UI components."""
    safe_files = [f for f in files if not is_excluded_ai_path(f.get("path", ""))]
    frameworks: List[str] = []
    dependencies: List[str] = []
    endpoints: List[str] = []
    models: List[str] = []
    components: List[str] = []

    paths_lower = {f["path"].lower() for f in safe_files}
    if any(p.endswith(".py") for p in paths_lower):
        frameworks.append("Python")
    if any(p.endswith((".ts", ".tsx")) for p in paths_lower):
        frameworks.append("TypeScript")
    elif any(p.endswith((".js", ".jsx")) for p in paths_lower):
        frameworks.append("JavaScript")

    pkg_raw = file_contents.get("package.json") or file_contents.get("frontend/package.json")
    if pkg_raw:
        try:
            pkg = json.loads(pkg_raw)
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
            dependencies.extend(sorted(deps.keys())[:30])
            if "react" in deps:
                frameworks.append("React")
            if "tailwindcss" in deps or "@tailwindcss/vite" in deps:
                frameworks.append("Tailwind CSS")
            if "vite" in deps:
                frameworks.append("Vite")
            if "express" in deps:
                frameworks.append("Express")
        except Exception:
            pass

    req_raw = file_contents.get("requirements.txt") or file_contents.get("backend/requirements.txt")
    if req_raw:
        for line in req_raw.splitlines():
            pkg_name = line.strip().split("==")[0].split(">=")[0].split("[")[0].strip()
            if pkg_name and not pkg_name.startswith("#"):
                dependencies.append(pkg_name)
                low = pkg_name.lower()
                if low == "fastapi" and "FastAPI" not in frameworks:
                    frameworks.append("FastAPI")
                elif low == "flask" and "Flask" not in frameworks:
                    frameworks.append("Flask")
                elif low == "sqlalchemy" and "SQLAlchemy" not in frameworks:
                    frameworks.append("SQLAlchemy")

    for path, body in file_contents.items():
        if is_excluded_ai_path(path) or not body:
            continue
        for m in re.finditer(r"@(?:router|app)\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)['\"]", body):
            endpoints.append(f"{m.group(1).upper()} {m.group(2)} ({path})")
        for m in re.finditer(r"class\s+([A-Z][A-Za-z0-9_]*)\s*\([^)]*(?:Base|BaseModel)", body):
            models.append(f"{m.group(1)} ({path})")
        if path.endswith((".tsx", ".jsx")):
            for m in re.finditer(r"export\s+(?:const|function)\s+([A-Z][A-Za-z0-9_]*)", body):
                components.append(f"{m.group(1)} ({path})")

    return {
        "frameworks": list(dict.fromkeys(frameworks)),
        "dependencies": list(dict.fromkeys(dependencies))[:40],
        "endpoints": endpoints[:25],
        "models": models[:25],
        "components": components[:25],
    }


def select_relevant_files(
    prompt: str,
    files: List[Dict[str, Any]],
    attached_paths: Optional[Iterable[str]] = None,
    max_files: int = 8,
) -> List[str]:
    """Select key config/entry files and prompt-relevant files without dumping the whole repo."""
    safe_files = [
        f for f in files
        if (f.get("file_type") or "text") == "text" and not is_excluded_ai_path(f.get("path", ""))
    ]
    tokens = {t for t in re.findall(r"[a-zA-Z0-9_]{3,}", (prompt or "").lower())}
    attached = {p.strip().lstrip("/") for p in (attached_paths or []) if p}
    priority_names = {
        "package.json",
        "requirements.txt",
        "pyproject.toml",
        "tsconfig.json",
        "readme.md",
        "main.py",
        "app.py",
        "index.html",
    }

    scored: List[Tuple[int, str]] = []
    for f in safe_files:
        path = f["path"]
        low = path.lower()
        name = PurePosixPath(low).name
        score = 0
        if path in attached:
            score += 100
        if name in priority_names:
            score += 30
        for tok in tokens:
            if tok in low:
                score += 12
        if score > 0:
            scored.append((score, path))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [p for _, p in scored[:max_files]]


def build_controlled_context_summary(
    ctx: ProjectAiContext,
    files: List[Dict[str, Any]],
    key_contents: Optional[Dict[str, str]] = None,
) -> str:
    """
    Build a bounded context summary under GEMINI_MAX_CONTEXT_CHARS without dumping
    every file in large repositories or exposing secrets.
    """
    visible_files = [f for f in files if not is_excluded_ai_path(f.get("path", ""))]
    arch = analyze_project_architecture(visible_files, key_contents or {})
    if arch["frameworks"]:
        ctx.tech_stack = arch["frameworks"]

    parts: List[str] = [
        f"Current Stage: {ctx.stage}",
        f"Detected Stack: {', '.join(arch['frameworks']) or 'Unknown'}",
        f"Project Files ({len(visible_files)}):",
        "\n".join(f"- {f['path']} ({f.get('file_type', 'text')})" for f in visible_files[:120]),
    ]
    if arch["dependencies"]:
        parts.append("Detected Dependencies: " + ", ".join(arch["dependencies"][:30]))
    if arch["endpoints"]:
        parts.append("Detected API Endpoints:\n" + "\n".join(f"- {e}" for e in arch["endpoints"]))
    if arch["models"]:
        parts.append("Detected Models/Schemas:\n" + "\n".join(f"- {m}" for m in arch["models"]))
    if arch["components"]:
        parts.append("Detected UI Components:\n" + "\n".join(f"- {c}" for c in arch["components"]))
    if ctx.plan_markdown:
        parts.append("Approved Architecture Plan:\n" + ctx.plan_markdown[:6000])
    if ctx.implemented_files:
        parts.append("Recently Implemented Files:\n" + "\n".join(f"- {p}" for p in ctx.implemented_files[-20:]))
    if ctx.last_errors:
        parts.append("Recent Execution Errors:\n" + "\n".join(ctx.last_errors[-5:]))
    if key_contents:
        parts.append("Relevant File Contents (secrets redacted):")
        for p, body in key_contents.items():
            if not is_excluded_ai_path(p):
                parts.append(f"--- {p} ---\n{redact_secrets_for_ai(body[:4000])}")

    combined = "\n\n".join(parts)
    return combined[: settings.GEMINI_MAX_CONTEXT_CHARS]
