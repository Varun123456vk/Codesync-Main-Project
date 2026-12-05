"""
Project-Aware Build System & Isolated Multi-Language Execution Service.

- Inspects project configuration files (requirements.txt, pyproject.toml, package.json,
  tsconfig.json, pom.xml, build.gradle, go.mod, .csproj, Cargo.toml, index.html).
- Discovers multiple valid entry points without assuming fixed filenames.
- Executes programs in an isolated per-user/per-run subprocess directory with stripped
  environment (no backend/Supabase/GitHub/SMTP secrets), bounded timeouts, output caps,
  process-tree termination, and automatic temporary workspace cleanup.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import psutil

from app.execution.config import execution_config
from app.execution.runtime_registry import (
    RUNTIME_BY_ID,
    detect_language_from_path,
    find_binary,
    probe_runtime,
)
from app.execution.sandbox_manager import validate_safe_relative_path

EXEC_RUNS_ROOT = (Path(__file__).resolve().parent.parent.parent / "storage" / "exec_runs").resolve()

# Active subprocess PIDs keyed by run_id so Stop immediately kills the process tree
_active_run_pids: Dict[str, int] = {}


@dataclass
class ParsedDiagnostic:
    file_path: str
    line: int
    column: int
    severity: str
    message: str
    source: str


@dataclass
class MultiLangExecutionResult:
    run_id: str
    language: str
    entry_file: str
    command: str
    compile_command: Optional[str]
    status: str  # completed | failed | compile_error | timed_out | stopped | runtime_missing | blocked
    exit_code: Optional[int]
    stdout: str
    stderr: str
    duration_ms: float
    phase: str  # run | compile | validate
    diagnostics: List[ParsedDiagnostic] = field(default_factory=list)
    execution_mode: str = "cloud"


def _kill_proc_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except Exception:
                pass
        parent.kill()
    except Exception:
        pass


def stop_active_execution(run_id: str) -> bool:
    pid = _active_run_pids.pop(run_id, None)
    if pid is None:
        return False
    _kill_proc_tree(pid)
    return True


def _isolated_exec_env(run_dir: Path) -> Dict[str, str]:
    """Strict stripped environment with zero CodeSync/Supabase/GitHub/SMTP secrets."""
    tmp_dir = (run_dir / ".codesync_tmp").resolve()
    tmp_dir.mkdir(parents=True, exist_ok=True)
    path_parts: List[str] = [
        str((run_dir / "node_modules" / ".bin").resolve()),
        str(Path(sys.executable).resolve().parent),
    ]
    if os.name == "nt" and Path("C:/Program Files/nodejs").is_dir():
        path_parts.append("C:\\Program Files\\nodejs")
    for part in os.environ.get("PATH", "").split(os.pathsep):
        if part and part not in path_parts:
            path_parts.append(part)

    env: Dict[str, str] = {
        "PATH": os.pathsep.join(path_parts),
        "HOME": str(run_dir),
        "USERPROFILE": str(run_dir),
        "TEMP": str(tmp_dir),
        "TMP": str(tmp_dir),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "FORCE_COLOR": "0",
        "NO_COLOR": "1",
    }
    if os.environ.get("SYSTEMROOT"):
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    if os.environ.get("SystemDrive"):
        env["SystemDrive"] = os.environ["SystemDrive"]
    return env


def inspect_project_build(files: Sequence[Tuple[str, str]]) -> Dict[str, Any]:
    """
    Inspect project configuration files and discover candidate entry points + build commands.
    """
    paths = [p.replace("\\", "/").lstrip("/") for p, _ in files]
    path_set = set(paths)
    by_lower = {p.lower(): p for p in paths}
    content_by_path = {p.replace("\\", "/").lstrip("/"): c for p, c in files}

    config_files_found: List[str] = []
    for cfg in (
        "requirements.txt",
        "pyproject.toml",
        "package.json",
        "package-lock.json",
        "tsconfig.json",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Cargo.toml",
        "go.mod",
    ):
        if cfg.lower() in by_lower:
            config_files_found.append(by_lower[cfg.lower()])

    csproj_files = [p for p in paths if p.lower().endswith(".csproj")]
    config_files_found.extend(csproj_files)

    # Candidate executable & web-preview entry points
    entry_points: List[Dict[str, Any]] = []
    for p in sorted(paths):
        info = detect_language_from_path(p, paths)
        if info.get("executable") or info.get("previewable"):
            entry_points.append(
                {
                    "path": p,
                    "language": info["language"],
                    "monaco_language": info["monaco_language"],
                    "executable": bool(info.get("executable")),
                    "previewable": bool(info.get("previewable")),
                    "installed": bool(info.get("installed")),
                }
            )

    profiles: List[Dict[str, str]] = []
    pkg_raw = content_by_path.get(by_lower.get("package.json", ""), "")
    if pkg_raw:
        try:
            pkg = json.loads(pkg_raw)
            scripts = pkg.get("scripts") or {}
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
            is_react_vite = "react" in deps or "vite" in deps
            if is_react_vite and "dev" in scripts:
                profiles.append({"id": "react_vite", "label": "React / Vite Dev Preview", "command": "npm run dev"})
            if "start" in scripts:
                profiles.append({"id": "npm_start", "label": "Node npm start", "command": "npm start"})
            if pkg.get("main"):
                profiles.append({"id": "node_main", "label": f"Node ({pkg['main']})", "command": f"node {pkg['main']}"})
        except Exception:
            pass

    if "pom.xml" in by_lower:
        profiles.append({"id": "java_maven", "label": "Java Maven", "command": "mvn compile && mvn exec:java"})
    if "build.gradle" in by_lower or "build.gradle.kts" in by_lower:
        profiles.append({"id": "java_gradle", "label": "Java Gradle", "command": "gradle run"})
    if "go.mod" in by_lower:
        profiles.append({"id": "go_mod", "label": "Go Module", "command": "go run ."})
    if csproj_files:
        profiles.append({"id": "dotnet_run", "label": ".NET Project", "command": "dotnet run"})
    if "requirements.txt" in by_lower or "pyproject.toml" in by_lower:
        py_entries = [ep["path"] for ep in entry_points if ep["language"] == "python"]
        default_py = py_entries[0] if py_entries else "main.py"
        profiles.append({"id": "python", "label": "Python Project", "command": f"python {default_py}"})
    if any(p.lower() == "index.html" or p.lower().endswith("/index.html") for p in paths):
        html_entry = next((p for p in paths if p.lower() == "index.html"), None) or next(
            p for p in paths if p.lower().endswith("/index.html")
        )
        profiles.append({"id": "web_preview", "label": "Web Preview", "command": f"preview {html_entry}"})

    return {
        "config_files": config_files_found,
        "entry_points": entry_points,
        "profiles": profiles,
    }


def parse_compiler_and_runtime_diagnostics(output: str, fallback_file: str, language: str) -> List[ParsedDiagnostic]:
    """Parse real file/line/column errors from Python, Node/TS, GCC/G++, javac, Go, and SQLite."""
    items: List[ParsedDiagnostic] = []
    seen = set()

    def _add(fp: str, line: int, col: int, sev: str, msg: str, src: str) -> None:
        key = (fp, line, col, msg)
        if key in seen:
            return
        seen.add(key)
        items.append(ParsedDiagnostic(file_path=fp, line=max(1, line), column=max(1, col), severity=sev, message=msg, source=src))

    lines = (output or "").splitlines()
    for idx, line_txt in enumerate(lines):
        # Python traceback: File "/path/to/main.py", line 12
        py_m = re.search(r'File "([^"]+)", line (\d+)', line_txt)
        if py_m:
            raw_fp = py_m.group(1).replace("\\", "/")
            fp = fallback_file if raw_fp.endswith(fallback_file) else Path(raw_fp).name
            msg = lines[-1].strip() if lines else "Python error"
            _add(fp, int(py_m.group(2)), 1, "error", msg, "python")
            continue

        # GCC / G++ / Go / TypeScript: file.cpp:10:5: error: ...
        cc_m = re.match(r"^([^:\s][^:]*):(\d+):(\d+):\s*(error|warning|fatal error):\s*(.+)$", line_txt.strip())
        if cc_m:
            fp = Path(cc_m.group(1).replace("\\", "/")).name
            sev = "warning" if cc_m.group(4) == "warning" else "error"
            _add(fp, int(cc_m.group(2)), int(cc_m.group(3)), sev, cc_m.group(5).strip(), language)
            continue

        # javac: Main.java:4: error: ';' expected
        jv_m = re.match(r"^([^:\s][^:]*):(\d+):\s*(error|warning):\s*(.+)$", line_txt.strip())
        if jv_m:
            fp = Path(jv_m.group(1).replace("\\", "/")).name
            _add(fp, int(jv_m.group(2)), 1, jv_m.group(3), jv_m.group(4).strip(), language)
            continue

        # Node.js stack: at ... (file.js:10:5) or file.js:10
        js_m = re.search(r"\(?([A-Za-z0-9_./\\-]+\.(?:js|mjs|cjs|ts)):(\d+)(?::(\d+))?\)?", line_txt)
        if js_m and "node:internal" not in line_txt:
            fp = Path(js_m.group(1).replace("\\", "/")).name
            msg = lines[0].strip() if lines else line_txt.strip()
            _add(fp, int(js_m.group(2)), int(js_m.group(3) or 1), "error", msg, language)
            continue

    return items[:50]


def _run_subprocess_bounded(
    cmd: List[str],
    *,
    cwd: Path,
    env: Dict[str, str],
    timeout_seconds: int,
    run_id: str,
) -> Tuple[int, str, str, bool]:
    """Run a child process outside FastAPI with strict timeout + psutil process-tree kill."""
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    _active_run_pids[run_id] = proc.pid
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        rc = proc.returncode if proc.returncode is not None else -1
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_proc_tree(proc.pid)
        try:
            stdout, stderr = proc.communicate(timeout=2)
        except Exception:
            stdout, stderr = "", ""
        rc = 124
    finally:
        _active_run_pids.pop(run_id, None)

    cap = execution_config.max_output_bytes
    return rc, (stdout or "")[:cap], (stderr or "")[:cap], timed_out


def _execute_sync(
    *,
    run_id: str,
    project_id: str,
    user_id: str,
    files: Sequence[Tuple[str, str]],
    binary_files: Sequence[Tuple[str, bytes]],
    entry_file: str,
    timeout_seconds: int,
) -> MultiLangExecutionResult:
    clean_entry = validate_safe_relative_path(entry_file)
    all_paths = [p for p, _ in files]
    detected = detect_language_from_path(clean_entry, all_paths)

    if detected.get("previewable"):
        return MultiLangExecutionResult(
            run_id=run_id,
            language=str(detected["language"]),
            entry_file=clean_entry,
            command=f"preview {clean_entry}",
            compile_command=None,
            status="completed",
            exit_code=0,
            stdout=f"Opened {clean_entry} in CodeSync Web Preview.",
            stderr="",
            duration_ms=0.0,
            phase="validate",
        )

    if not detected.get("executable"):
        return MultiLangExecutionResult(
            run_id=run_id,
            language=str(detected["language"]),
            entry_file=clean_entry,
            command=clean_entry,
            compile_command=None,
            status="blocked",
            exit_code=1,
            stdout="",
            stderr=str(detected.get("reason") or "File is not executable."),
            duration_ms=0.0,
            phase="validate",
        )

    lang = str(detected["language"])
    spec = RUNTIME_BY_ID.get(lang)
    probe = probe_runtime(spec) if spec else None
    if not probe or not probe.installed:
        hint = spec.install_hint if spec else "Install the required runtime."
        return MultiLangExecutionResult(
            run_id=run_id,
            language=lang,
            entry_file=clean_entry,
            command=clean_entry,
            compile_command=None,
            status="runtime_missing",
            exit_code=127,
            stdout="",
            stderr=f"{spec.display_name if spec else lang} runtime is not installed on this execution host. {hint}",
            duration_ms=0.0,
            phase="validate",
        )

    # Materialize isolated per-user, per-run directory
    run_dir = (EXEC_RUNS_ROOT / project_id / user_id / run_id).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    env = _isolated_exec_env(run_dir)
    started = time.perf_counter()

    try:
        for rel_path, content in files:
            safe_rel = validate_safe_relative_path(rel_path)
            dest = (run_dir / safe_rel).resolve()
            if not str(dest).startswith(str(run_dir) + os.sep):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content or "", encoding="utf-8")

        for rel_path, raw_bytes in binary_files:
            safe_rel = validate_safe_relative_path(rel_path)
            dest = (run_dir / safe_rel).resolve()
            if not str(dest).startswith(str(run_dir) + os.sep):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw_bytes)

        entry_abs = (run_dir / clean_entry).resolve()
        if not entry_abs.is_file():
            return MultiLangExecutionResult(
                run_id=run_id,
                language=lang,
                entry_file=clean_entry,
                command=clean_entry,
                compile_command=None,
                status="failed",
                exit_code=1,
                stdout="",
                stderr=f"Entry file '{clean_entry}' not found in project.",
                duration_ms=0.0,
                phase="validate",
            )

        compile_cmd_str: Optional[str] = None
        run_cmd: List[str]
        run_cmd_str: str

        if lang == "python":
            py_bin = probe.executable_path or sys.executable
            run_cmd = [py_bin, clean_entry]
            run_cmd_str = f"python {clean_entry}"

        elif lang == "javascript":
            node_bin = probe.executable_path or find_binary("node") or "node"
            run_cmd = [node_bin, clean_entry]
            run_cmd_str = f"node {clean_entry}"

        elif lang == "typescript":
            tsx_bin = find_binary("tsx")
            tsc_bin = find_binary("tsc")
            node_bin = find_binary("node") or "node"
            if tsx_bin:
                run_cmd = [tsx_bin, clean_entry]
                run_cmd_str = f"tsx {clean_entry}"
            elif tsc_bin:
                out_js_dir = run_dir / ".codesync_ts_out"
                out_js_dir.mkdir(exist_ok=True)
                compile_cmd = [tsc_bin, clean_entry, "--outDir", str(out_js_dir), "--target", "ES2020", "--module", "commonjs"]
                compile_cmd_str = f"tsc {clean_entry}"
                c_rc, c_out, c_err, c_to = _run_subprocess_bounded(
                    compile_cmd, cwd=run_dir, env=env, timeout_seconds=timeout_seconds, run_id=run_id
                )
                if c_rc != 0 or c_to:
                    elapsed = round((time.perf_counter() - started) * 1000, 2)
                    combined = (c_err or c_out).strip()
                    return MultiLangExecutionResult(
                        run_id=run_id,
                        language=lang,
                        entry_file=clean_entry,
                        command=compile_cmd_str,
                        compile_command=compile_cmd_str,
                        status="timed_out" if c_to else "compile_error",
                        exit_code=c_rc,
                        stdout=c_out,
                        stderr=c_err or c_out,
                        duration_ms=elapsed,
                        phase="compile",
                        diagnostics=parse_compiler_and_runtime_diagnostics(combined, clean_entry, lang),
                    )
                compiled_js = out_js_dir / (Path(clean_entry).stem + ".js")
                run_cmd = [node_bin, str(compiled_js)]
                run_cmd_str = f"node {compiled_js.name}"
            else:
                return MultiLangExecutionResult(
                    run_id=run_id,
                    language=lang,
                    entry_file=clean_entry,
                    command=f"tsx {clean_entry}",
                    compile_command=None,
                    status="runtime_missing",
                    exit_code=127,
                    stdout="",
                    stderr="TypeScript compiler (`tsc`) or `tsx` is not installed. Install with `npm install -D typescript tsx`.",
                    duration_ms=0.0,
                    phase="validate",
                )

        elif lang == "java":
            javac_bin = find_binary("javac") or "javac"
            java_bin = find_binary("java") or "java"
            classes_dir = run_dir / ".codesync_classes"
            classes_dir.mkdir(exist_ok=True)
            compile_cmd = [javac_bin, "-d", str(classes_dir), clean_entry]
            compile_cmd_str = f"javac {clean_entry}"
            c_rc, c_out, c_err, c_to = _run_subprocess_bounded(
                compile_cmd, cwd=run_dir, env=env, timeout_seconds=timeout_seconds, run_id=run_id
            )
            if c_rc != 0 or c_to:
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                combined = (c_err or c_out).strip()
                return MultiLangExecutionResult(
                    run_id=run_id,
                    language=lang,
                    entry_file=clean_entry,
                    command=compile_cmd_str,
                    compile_command=compile_cmd_str,
                    status="timed_out" if c_to else "compile_error",
                    exit_code=c_rc,
                    stdout=c_out,
                    stderr=c_err or c_out,
                    duration_ms=elapsed,
                    phase="compile",
                    diagnostics=parse_compiler_and_runtime_diagnostics(combined, clean_entry, lang),
                )
            main_class = Path(clean_entry).stem
            run_cmd = [java_bin, "-cp", str(classes_dir), main_class]
            run_cmd_str = f"java {main_class}"

        elif lang in ("c", "cpp"):
            compiler = find_binary("gcc" if lang == "c" else "g++") or ("gcc" if lang == "c" else "g++")
            exe_name = "program.exe" if os.name == "nt" else "program"
            exe_path = run_dir / exe_name
            compile_cmd = [compiler, clean_entry, "-o", str(exe_path)]
            compile_cmd_str = f"{Path(compiler).name} {clean_entry} -o {exe_name}"
            c_rc, c_out, c_err, c_to = _run_subprocess_bounded(
                compile_cmd, cwd=run_dir, env=env, timeout_seconds=timeout_seconds, run_id=run_id
            )
            if c_rc != 0 or c_to:
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                combined = (c_err or c_out).strip()
                return MultiLangExecutionResult(
                    run_id=run_id,
                    language=lang,
                    entry_file=clean_entry,
                    command=compile_cmd_str,
                    compile_command=compile_cmd_str,
                    status="timed_out" if c_to else "compile_error",
                    exit_code=c_rc,
                    stdout=c_out,
                    stderr=c_err or c_out,
                    duration_ms=elapsed,
                    phase="compile",
                    diagnostics=parse_compiler_and_runtime_diagnostics(combined, clean_entry, lang),
                )
            run_cmd = [str(exe_path)]
            run_cmd_str = f"./{exe_name}"

        elif lang == "go":
            go_bin = find_binary("go") or "go"
            if (run_dir / "go.mod").is_file():
                run_cmd = [go_bin, "run", "."]
                run_cmd_str = "go run ."
            else:
                run_cmd = [go_bin, "run", clean_entry]
                run_cmd_str = f"go run {clean_entry}"

        elif lang == "csharp":
            dotnet_bin = find_binary("dotnet") or "dotnet"
            run_cmd = [dotnet_bin, "run"]
            run_cmd_str = "dotnet run"

        elif lang == "php":
            php_bin = find_binary("php") or "php"
            run_cmd = [php_bin, clean_entry]
            run_cmd_str = f"php {clean_entry}"

        elif lang == "bash":
            bash_bin = find_binary("bash") or "bash"
            run_cmd = [bash_bin, clean_entry]
            run_cmd_str = f"bash {clean_entry}"

        elif lang == "sql":
            # Execute SQL script against an isolated per-run SQLite database via subprocess
            helper = (
                "import sqlite3, sys; "
                "sql = open(sys.argv[1], encoding='utf-8').read(); "
                "conn = sqlite3.connect('codesync_sandbox.db'); "
                "cur = conn.cursor(); "
                "stmts = [s.strip() for s in sql.split(';') if s.strip()]; "
                "\nfor s in stmts:\n"
                "  cur.execute(s)\n"
                "  if cur.description:\n"
                "    cols = [d[0] for d in cur.description]\n"
                "    print(' | '.join(cols))\n"
                "    print('-' * max(12, len(' | '.join(cols))))\n"
                "    for row in cur.fetchall(): print(' | '.join(str(v) for v in row))\n"
                "conn.commit(); conn.close()"
            )
            helper_file = run_dir / ".codesync_sql_runner.py"
            helper_file.write_text(helper, encoding="utf-8")
            run_cmd = [sys.executable, str(helper_file), clean_entry]
            run_cmd_str = f"sqlite3 < {clean_entry}"

        else:
            return MultiLangExecutionResult(
                run_id=run_id,
                language=lang,
                entry_file=clean_entry,
                command=clean_entry,
                compile_command=None,
                status="blocked",
                exit_code=1,
                stdout="",
                stderr=f"Unsupported language '{lang}'.",
                duration_ms=0.0,
                phase="validate",
            )

        rc, out, err, timed_out = _run_subprocess_bounded(
            run_cmd, cwd=run_dir, env=env, timeout_seconds=timeout_seconds, run_id=run_id
        )
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        status_val = "timed_out" if timed_out else ("completed" if rc == 0 else "failed")
        if timed_out and not err:
            err = f"Execution timed out after {timeout_seconds}s."
        diags = parse_compiler_and_runtime_diagnostics(err or out, clean_entry, lang) if rc != 0 else []
        return MultiLangExecutionResult(
            run_id=run_id,
            language=lang,
            entry_file=clean_entry,
            command=run_cmd_str,
            compile_command=compile_cmd_str,
            status=status_val,
            exit_code=rc,
            stdout=out,
            stderr=err,
            duration_ms=elapsed,
            phase="run",
            diagnostics=diags,
        )
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


async def execute_project_program(
    *,
    project_id: str,
    user_id: str,
    files: Sequence[Tuple[str, str]],
    binary_files: Sequence[Tuple[str, bytes]],
    entry_file: str,
    timeout_seconds: int = 10,
    run_id: Optional[str] = None,
) -> MultiLangExecutionResult:
    rid = run_id or str(uuid.uuid4())
    clamped_timeout = max(1, min(int(timeout_seconds or 10), execution_config.max_timeout_seconds))
    return await asyncio.to_thread(
        _execute_sync,
        run_id=rid,
        project_id=project_id,
        user_id=user_id,
        files=files,
        binary_files=binary_files,
        entry_file=entry_file,
        timeout_seconds=clamped_timeout,
    )
