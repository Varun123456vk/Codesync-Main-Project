"""
Multi-Language Runtime Registry & Real Host Probe for CodeSync.

Defines supported language specifications, Monaco mappings, extension detection,
and real binary/version probing. Never fabricates runtime availability:
languages whose required compilers/runtimes are absent report `installed=False`
with actionable installation guidance.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


NON_EXECUTABLE_DOC_EXTENSIONS = (".md", ".markdown", ".mdx", ".txt", ".rst")
NON_EXECUTABLE_DATA_EXTENSIONS = (
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".xml",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".lock",
)


@dataclass(frozen=True)
class LanguageRuntimeSpec:
    id: str
    display_name: str
    monaco_language: str
    extensions: Tuple[str, ...]
    required_binaries: Tuple[str, ...]
    version_args: Tuple[str, ...]
    execution_kind: str  # interpreted | compiled | preview | database | shell
    install_hint: str
    supports_build_files: Tuple[str, ...] = ()


@dataclass
class RuntimeProbeResult:
    id: str
    display_name: str
    monaco_language: str
    execution_kind: str
    installed: bool
    executable_path: Optional[str]
    version: Optional[str]
    status_label: str  # Installed | Not Installed | Preview Ready
    install_hint: str
    extensions: List[str]


RUNTIME_SPECS: Tuple[LanguageRuntimeSpec, ...] = (
    LanguageRuntimeSpec(
        id="python",
        display_name="Python",
        monaco_language="python",
        extensions=(".py",),
        required_binaries=("python", "python3"),
        version_args=("--version",),
        execution_kind="interpreted",
        install_hint="Install Python 3.11+ from https://www.python.org/downloads/ and ensure python is on PATH.",
        supports_build_files=("requirements.txt", "pyproject.toml"),
    ),
    LanguageRuntimeSpec(
        id="javascript",
        display_name="JavaScript",
        monaco_language="javascript",
        extensions=(".js", ".mjs", ".cjs"),
        required_binaries=("node",),
        version_args=("--version",),
        execution_kind="interpreted",
        install_hint="Install Node.js LTS from https://nodejs.org/.",
        supports_build_files=("package.json", "package-lock.json"),
    ),
    LanguageRuntimeSpec(
        id="typescript",
        display_name="TypeScript",
        monaco_language="typescript",
        extensions=(".ts",),
        required_binaries=("node",),
        version_args=("--version",),
        execution_kind="interpreted",
        install_hint="Install Node.js LTS and TypeScript/tsx (`npm install -D typescript tsx`).",
        supports_build_files=("tsconfig.json", "package.json"),
    ),
    LanguageRuntimeSpec(
        id="react",
        display_name="React (Vite)",
        monaco_language="typescript",
        extensions=(".jsx", ".tsx"),
        required_binaries=("node", "npm"),
        version_args=("--version",),
        execution_kind="preview",
        install_hint="Install Node.js LTS and run `npm install` in the React/Vite project.",
        supports_build_files=("package.json", "vite.config.ts", "vite.config.js"),
    ),
    LanguageRuntimeSpec(
        id="html",
        display_name="HTML",
        monaco_language="html",
        extensions=(".html", ".htm"),
        required_binaries=(),
        version_args=(),
        execution_kind="preview",
        install_hint="Rendered directly inside CodeSync's sandboxed Web Preview.",
    ),
    LanguageRuntimeSpec(
        id="css",
        display_name="CSS",
        monaco_language="css",
        extensions=(".css", ".scss"),
        required_binaries=(),
        version_args=(),
        execution_kind="preview",
        install_hint="Rendered with linked HTML inside CodeSync's sandboxed Web Preview.",
    ),
    LanguageRuntimeSpec(
        id="java",
        display_name="Java",
        monaco_language="java",
        extensions=(".java",),
        required_binaries=("javac", "java"),
        version_args=("-version",),
        execution_kind="compiled",
        install_hint="Install OpenJDK 17+ (including javac) and add JDK bin to PATH.",
        supports_build_files=("pom.xml", "build.gradle", "build.gradle.kts"),
    ),
    LanguageRuntimeSpec(
        id="c",
        display_name="C",
        monaco_language="c",
        extensions=(".c",),
        required_binaries=("gcc",),
        version_args=("--version",),
        execution_kind="compiled",
        install_hint="Install GCC (MinGW-w64 / MSYS2 on Windows, build-essential on Linux, Xcode CLT on macOS).",
        supports_build_files=("Makefile", "CMakeLists.txt"),
    ),
    LanguageRuntimeSpec(
        id="cpp",
        display_name="C++",
        monaco_language="cpp",
        extensions=(".cpp", ".cc", ".cxx", ".hpp"),
        required_binaries=("g++",),
        version_args=("--version",),
        execution_kind="compiled",
        install_hint="Install G++ (MinGW-w64 / MSYS2 on Windows, build-essential on Linux, Xcode CLT on macOS).",
        supports_build_files=("Makefile", "CMakeLists.txt"),
    ),
    LanguageRuntimeSpec(
        id="php",
        display_name="PHP",
        monaco_language="php",
        extensions=(".php",),
        required_binaries=("php",),
        version_args=("--version",),
        execution_kind="interpreted",
        install_hint="Install PHP 8.x from https://www.php.net/downloads and add php to PATH.",
        supports_build_files=("composer.json",),
    ),
    LanguageRuntimeSpec(
        id="go",
        display_name="Go",
        monaco_language="go",
        extensions=(".go",),
        required_binaries=("go",),
        version_args=("version",),
        execution_kind="compiled",
        install_hint="Install Go from https://go.dev/dl/ and ensure `go` is on PATH.",
        supports_build_files=("go.mod",),
    ),
    LanguageRuntimeSpec(
        id="csharp",
        display_name="C#",
        monaco_language="csharp",
        extensions=(".cs",),
        required_binaries=("dotnet",),
        version_args=("--version",),
        execution_kind="compiled",
        install_hint="Install .NET SDK 8+ from https://dotnet.microsoft.com/download.",
        supports_build_files=(".csproj",),
    ),
    LanguageRuntimeSpec(
        id="sql",
        display_name="SQL (SQLite)",
        monaco_language="sql",
        extensions=(".sql",),
        required_binaries=("python",),  # Python built-in sqlite3 module executes SQLite queries safely
        version_args=(),
        execution_kind="database",
        install_hint="Uses Python's built-in SQLite engine (or sqlite3 CLI when installed).",
    ),
    LanguageRuntimeSpec(
        id="bash",
        display_name="Bash",
        monaco_language="shell",
        extensions=(".sh", ".bash"),
        required_binaries=("bash",),
        version_args=("--version",),
        execution_kind="shell",
        install_hint="Install Git Bash / WSL on Windows or bash on Linux/macOS.",
    ),
)

RUNTIME_BY_ID: Dict[str, LanguageRuntimeSpec] = {spec.id: spec for spec in RUNTIME_SPECS}


def find_binary(name: str) -> Optional[str]:
    """Locate a real runtime binary on the host without fabricating availability."""
    if name in ("python", "python3", "py"):
        return sys.executable
    if os.name == "nt":
        if name in ("npm", "npx"):
            cand = shutil.which(f"{name}.cmd") or shutil.which(name)
            if cand:
                return cand
            win_cand = Path("C:/Program Files/nodejs") / f"{name}.cmd"
            if win_cand.is_file():
                return str(win_cand)
            return None
        if name == "node":
            cand = shutil.which("node.exe") or shutil.which("node")
            if cand:
                return cand
            win_node = Path("C:/Program Files/nodejs/node.exe")
            if win_node.is_file():
                return str(win_node)
            return None
    return shutil.which(name)


def _read_version_line(binary_path: str, args: Sequence[str]) -> Optional[str]:
    try:
        res = subprocess.run(
            [binary_path, *args],
            capture_output=True,
            text=True,
            timeout=4,
        )
        raw = (res.stdout or res.stderr or "").strip()
        if not raw:
            return None
        return raw.splitlines()[0].strip()[:120]
    except Exception:
        return None


def probe_runtime(spec: LanguageRuntimeSpec) -> RuntimeProbeResult:
    """Probe the host for a language runtime and return its real status & version."""
    if spec.id in ("html", "css"):
        return RuntimeProbeResult(
            id=spec.id,
            display_name=spec.display_name,
            monaco_language=spec.monaco_language,
            execution_kind=spec.execution_kind,
            installed=True,
            executable_path="codesync-web-preview",
            version="Browser Sandbox",
            status_label="Preview Ready",
            install_hint=spec.install_hint,
            extensions=list(spec.extensions),
        )

    if spec.id == "sql":
        cli_path = find_binary("sqlite3")
        py_path = find_binary("python")
        if cli_path or py_path:
            return RuntimeProbeResult(
                id=spec.id,
                display_name=spec.display_name,
                monaco_language=spec.monaco_language,
                execution_kind=spec.execution_kind,
                installed=True,
                executable_path=cli_path or py_path,
                version=f"SQLite {sqlite3.sqlite_version}",
                status_label="Installed",
                install_hint=spec.install_hint,
                extensions=list(spec.extensions),
            )

    found_paths: List[str] = []
    if spec.id == "python":
        for cand in spec.required_binaries:
            p = find_binary(cand)
            if p:
                found_paths.append(p)
                break
    else:
        for req_bin in spec.required_binaries:
            p = find_binary(req_bin)
            if not p:
                return RuntimeProbeResult(
                    id=spec.id,
                    display_name=spec.display_name,
                    monaco_language=spec.monaco_language,
                    execution_kind=spec.execution_kind,
                    installed=False,
                    executable_path=None,
                    version=None,
                    status_label="Not Installed",
                    install_hint=spec.install_hint,
                    extensions=list(spec.extensions),
                )
            found_paths.append(p)

    primary = found_paths[0] if found_paths else None
    version = _read_version_line(primary, spec.version_args) if primary and spec.version_args else None

    if spec.id == "typescript" and primary:
        # Check if tsc or tsx is available globally or via npx; Node is installed, tsx/tsc may be project-local
        tsc_bin = find_binary("tsc")
        tsx_bin = find_binary("tsx")
        if tsc_bin:
            tsc_ver = _read_version_line(tsc_bin, ("--version",))
            version = f"{version} ({tsc_ver})" if tsc_ver else version
        elif tsx_bin:
            tsx_ver = _read_version_line(tsx_bin, ("--version",))
            version = f"{version} (tsx {tsx_ver})" if tsx_ver else version
        else:
            version = f"{version} (uses project tsc/tsx)" if version else "Node.js (project tsc/tsx)"

    return RuntimeProbeResult(
        id=spec.id,
        display_name=spec.display_name,
        monaco_language=spec.monaco_language,
        execution_kind=spec.execution_kind,
        installed=bool(primary),
        executable_path=primary,
        version=version,
        status_label="Installed" if primary else "Not Installed",
        install_hint=spec.install_hint,
        extensions=list(spec.extensions),
    )


def get_runtime_registry_snapshot() -> List[RuntimeProbeResult]:
    """Return probed runtime statuses for all registered languages."""
    return [probe_runtime(spec) for spec in RUNTIME_SPECS]


def detect_language_from_path(
    file_path: str,
    project_paths: Optional[Iterable[str]] = None,
) -> Dict[str, object]:
    """
    Detect language, Monaco syntax mode, and executability from file extension + project context.
    Never treats documentation or binary/data files as executable code.
    """
    clean = (file_path or "").strip()
    lower = clean.lower()

    if lower.endswith(NON_EXECUTABLE_DOC_EXTENSIONS):
        return {
            "language": "markdown" if lower.endswith((".md", ".markdown", ".mdx")) else "plaintext",
            "monaco_language": "markdown" if lower.endswith((".md", ".markdown", ".mdx")) else "plaintext",
            "executable": False,
            "previewable": False,
            "reason": "This file is documentation and cannot be executed.",
        }

    if lower.endswith(NON_EXECUTABLE_DATA_EXTENSIONS):
        ext = Path(lower).suffix.lstrip(".") or "plaintext"
        monaco_map = {"json": "json", "yml": "yaml", "yaml": "yaml", "xml": "xml", "svg": "xml", "toml": "ini"}
        return {
            "language": ext,
            "monaco_language": monaco_map.get(ext, "plaintext"),
            "executable": False,
            "previewable": False,
            "reason": f"Cannot execute '{Path(clean).name}': this file is not an executable source file.",
        }

    # React/JSX/TSX vs plain TypeScript/JavaScript
    if lower.endswith((".jsx", ".tsx")):
        spec = RUNTIME_BY_ID["react"]
        probe = probe_runtime(spec)
        return {
            "language": spec.id,
            "monaco_language": spec.monaco_language,
            "executable": False,
            "previewable": True,
            "installed": probe.installed,
            "version": probe.version,
            "reason": None if probe.installed else spec.install_hint,
        }

    for spec in RUNTIME_SPECS:
        if any(lower.endswith(ext) for ext in spec.extensions):
            probe = probe_runtime(spec)
            is_preview = spec.execution_kind == "preview"
            return {
                "language": spec.id,
                "monaco_language": spec.monaco_language,
                "executable": not is_preview,
                "previewable": is_preview,
                "installed": probe.installed,
                "version": probe.version,
                "reason": None if probe.installed else f"{spec.display_name} runtime is not installed. {spec.install_hint}",
            }

    return {
        "language": "plaintext",
        "monaco_language": "plaintext",
        "executable": False,
        "previewable": False,
        "installed": False,
        "version": None,
        "reason": f"Unsupported file extension for '{Path(clean).name}'.",
    }
