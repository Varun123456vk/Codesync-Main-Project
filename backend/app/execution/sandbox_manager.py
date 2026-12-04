"""
Sandbox Manager: validates execution inputs, checks Docker availability,
and constructs hardened, non-privileged Docker container arguments.
"""
import shutil
import subprocess
from pathlib import Path
from typing import List, Tuple

from fastapi import HTTPException, status

from app.execution.config import execution_config


def is_docker_available() -> Tuple[bool, str]:
    """Checks whether the Docker CLI and Docker Engine daemon are available."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False, "Docker CLI is not installed on the host."
    try:
        res = subprocess.run(
            [docker_bin, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=4,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "Docker daemon is not running.").strip()
            return False, f"Docker daemon unavailable: {err}"
        return True, f"Docker {res.stdout.strip()}"
    except Exception as exc:
        return False, f"Docker check failed: {exc}"


def validate_safe_relative_path(raw_path: str) -> str:
    """
    Validates a file path to prevent directory traversal (`../`),
    absolute paths, backslashes escaping root, or null bytes.
    """
    if not raw_path or "\x00" in raw_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path.",
        )
    normalized = raw_path.strip().replace("\\", "/").lstrip("/")
    if not normalized:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File path cannot be empty.",
        )
    parts = Path(normalized).parts
    if any(p in ("..", "") for p in parts) or normalized.startswith("/") or ":" in normalized:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsafe file path rejected: {raw_path}",
        )
    return normalized


def normalize_language(language: str, entry_file: str) -> str:
    """Normalizes and validates supported execution languages (currently Node.js only)."""
    lower_entry = (entry_file or "").strip().lower()
    if lower_entry.endswith((".md", ".markdown", ".mdx", ".txt", ".rst")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This file is documentation and cannot be executed.",
        )
    if lower_entry.endswith(
        (".json", ".css", ".scss", ".html", ".htm", ".xml", ".svg", ".yml", ".yaml", ".toml", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot execute '{Path(entry_file).name}': this file is not an executable script.",
        )

    lang = (language or "").strip().lower()
    if lang in ("js", "javascript", "node", "nodejs"):
        return "nodejs"
    if lang in ("python", "py"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Python Docker sandbox runner is not implemented yet. Only Node.js (.js/.mjs/.cjs) execution is supported in Phase 5.",
        )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unsupported execution language '{language}'. Supported runtime: nodejs.",
    )


def validate_project_bundle(files: list[tuple[str, str]], entry_file: str) -> tuple[str, list[tuple[str, str]]]:
    """Validates file count, total payload size, safe paths, and entry file existence."""
    if len(files) > execution_config.max_file_count:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Project exceeds maximum file limit ({execution_config.max_file_count}).",
        )

    clean_entry = validate_safe_relative_path(entry_file)
    total_bytes = 0
    safe_files: list[tuple[str, str]] = []
    found_entry = False

    for path, content in files:
        safe_path = validate_safe_relative_path(path)
        encoded_len = len((content or "").encode("utf-8"))
        total_bytes += encoded_len
        if total_bytes > execution_config.max_project_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Project source exceeds maximum sandbox size limit (5 MB).",
            )
        if safe_path == clean_entry:
            found_entry = True
        safe_files.append((safe_path, content or ""))

    if not found_entry:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Entry file '{clean_entry}' does not exist in this project.",
        )

    return clean_entry, safe_files


def build_docker_run_command(
    container_name: str,
    workdir: str,
    entry_file: str,
) -> List[str]:
    """
    Constructs a strict, argument-array `docker run` command with:
    - Network disabled (--network=none)
    - Non-root user (--user=10001:10001)
    - Dropped Linux capabilities & no-new-privileges
    - Memory, swap, CPU, and PID limits
    - Read-only root filesystem & read-only explicit workspace mount
    """
    return [
        "docker",
        "run",
        "--rm",
        "--init",
        "--name",
        container_name,
        "--network=none",
        f"--memory={execution_config.memory_limit}",
        f"--memory-swap={execution_config.memory_limit}",
        f"--cpus={execution_config.cpu_limit}",
        f"--pids-limit={execution_config.pids_limit}",
        "--user=10001:10001",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=32m",
        "-e",
        "NODE_ENV=production",
        "-e",
        "HOME=/tmp",
        "-v",
        f"{workdir}:/workspace:ro",
        "-w",
        "/workspace",
        execution_config.sandbox_image,
        "node",
        entry_file,
    ]
