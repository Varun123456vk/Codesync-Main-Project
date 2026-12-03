# CodeSync — Docker Sandbox Execution Guide

This document describes how to build and run the isolated **Node.js** execution sandbox for CodeSync.

---

## 1. Supported Runtimes

- **Currently supported in Docker Sandbox**: `nodejs` / `javascript` (`.js`, `.mjs`, `.cjs`)
- **Not yet implemented in Docker Sandbox**: `python` (requests for Python Docker sandbox execution explicitly return `400 Bad Request` until a dedicated Python sandbox runner is added).

---

## 2. Build the Sandbox Image

From `codesync/backend`:

```powershell
docker build -f docker/node-sandbox.Dockerfile -t codesync-node-sandbox:latest .
```

Verify the image:

```powershell
docker run --rm --network=none codesync-node-sandbox:latest node --version
```

---

## 3. Enforced Container Security Restrictions

Every sandbox container launched by `backend/app/execution/sandbox_manager.py` runs with:

- `--network=none` (no outbound or inbound network access)
- `--user=10001:10001` (non-root execution)
- `--cap-drop=ALL` and `--security-opt=no-new-privileges:true`
- `--memory=128m` and `--memory-swap=128m`
- `--cpus=0.5` and `--pids-limit=64`
- `--read-only` root filesystem with `--tmpfs /tmp:rw,noexec,nosuid,size=32m`
- Read-only workspace mount `-v <temp_workdir>:/workspace:ro` (no host filesystem or Docker socket exposed)
- Bounded output buffer (`64 KB`) and strict execution timeout (`1–30s`, default `10s`)
- Automatic removal of both the container (`docker rm -f`) and temporary workspace directory on completion, timeout, or stop.

---

## 4. Execution API & WebSocket Endpoints

- `GET /api/runs/runtime-status` — Checks Docker Engine availability and supported runtimes.
- `POST /api/projects/{project_id}/runs` — Starts a sandboxed Node.js run (`entry_file`, `language`, `timeout_seconds`).
- `GET /api/runs/{run_id}` — Fetches run metadata and status (`queued`, `preparing`, `running`, `completed`, `failed`, `stopped`, `timed_out`).
- `POST /api/runs/{run_id}/stop` — Terminates a running container and cleans up resources.
- `GET /api/projects/{project_id}/runs` — Lists recent execution history for the project.
- `WS /ws/runs/{run_id}?token=<SUPABASE_ACCESS_TOKEN>` — Streams live `status`, `stdout`, `stderr`, `completed`, `timeout`, and `stopped` events.
