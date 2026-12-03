# CodeSync — Phase 9 Test & Evaluation Report

**Report Date:** 2026-12-04  
**Environment:** Windows host, Python 3.13.9 (`venv`), PostgreSQL 17 (`127.0.0.1:5432`), Node.js v26.14.0 (`Vite 8.3.5`, `Vitest 5.1.2`, `Playwright 1.65.2` using installed Google Chrome channel)

---

## 1. Summary of Executed Suites

| Suite | Scope | Result | Timing |
| :--- | :--- | :--- | :--- |
| **Backend Pytest Suite** (`.\venv\Scripts\pytest.exe -v`) | Full 21-test backend API, Auth, GitHub, Yjs/WS, CDP Debug, Code-Change Awareness, Reliability & Phase 9 Benchmarks | **19 Passed, 2 Skipped** *(live Docker tests skipped: Docker CLI not installed on host)* | 76.23s |
| **Frontend Unit Tests** (`npm.cmd test` — Vitest + Testing Library + Yjs) | Yjs concurrent convergence, `CodeChangeBanner` UI actions, `VariablesPanel` & `CallStackPanel` | **3 Passed (3/3)** | 479ms test / 14.76s run |
| **Frontend Lint & Build** (`npm.cmd run lint`, `npm.cmd run build`) | `oxlint` across 35 files; `tsc -b && vite build` (`2842` modules) | **0 Lint Errors** (`30` warnings), **Build Passed** | 727ms lint / 4.82s build |
| **Playwright E2E Suite** (`npm.cmd run test:e2e`, Chrome channel) | Route guard + dual-browser spec (`e2e/codesync.spec.ts`) | **1 Passed, 1 Skipped** *(dual-user interactive flow requires `CODESYNC_E2E_USER_*` credentials & Docker)* | 8.8s |

---

## 2. Phase 9 Verification Matrix (`T1`–`T10`)

| Test ID | Scenario | Expected Result | Observed Evidence & Status | Test Reference |
| :--- | :--- | :--- | :--- | :--- |
| **T1** | Two users type on the same line simultaneously | Identical converged text, zero lost edits | **PASS** — Both users typed concurrently on line 1 (`/*B*/ ` + ` /*A*/`); `doc_a`, `doc_b`, and server `pycrdt` converged to identical text (`13` samples measured) | `backend/tests/test_phase9_evaluation.py::test_t1_same_line_concurrent_edits_and_latency` + `src/tests/phase9.unit.test.tsx` |
| **T2** | Three or more users edit different files simultaneously | All files remain consistent with zero cross-talk | **PASS** — 3 authenticated users concurrently mutated `src/mod_0.js`..`mod_2.js` across isolated rooms; 100% consistency | `backend/tests/test_phase9_evaluation.py::test_t2_t9_three_users_multifile_and_server_restart_persistence` |
| **T3** | User disconnects/edits offline, then reconnects | Edits merge automatically without conflict | **PASS** — Peer B disconnected, Peer A appended online while Peer B inserted header offline, Peer B reconnected -> 100% convergence | `backend/tests/test_phase8_reliability.py::test_file_upload_ws_heartbeat_and_offline_yjs_reconnect` |
| **T4** | Non-member tries to open a project | Access denied (`403` / rejected WS) | **PASS** — Outsider HTTP calls return `403`; unauthenticated & non-member `/ws/projects/*` & `/ws/yjs/*` close (`4401`/`4403`) | `backend/tests/test_codesync_e2e.py::test_security_access_control_and_invitation_claiming`, `test_websocket_yjs_relay_two_clients` |
| **T5** | Viewer tries to edit | Edit rejected | **PASS** — Viewer `PATCH /files/*` & `/files/upload` return `403`; Viewer Yjs mutation frames dropped on server | `backend/tests/test_codesync_e2e.py`, `backend/tests/test_phase8_reliability.py` |
| **T6** | Set breakpoint and run debug | Execution pauses at breakpoint; inspect vars/stack | **PASS (Mocked CDP) / SKIPPED (Live Docker)** — Protocol pause, frame stack, and nested object variables pass in mocked Docker/CDP; live container execution skipped on host without Docker CLI; Python `bdb` breakpoint pause passes live | `backend/tests/test_collaborative_debug_cdp.py`, `backend/tests/test_codesync_e2e.py` |
| **T7** | User B edits while User A is paused in debug | User A receives `code-changed` notification & banner; non-owners excluded | **PASS (Backend WS + UI Unit)** — Debounced `code-changed` + `debug-session-stale` delivered strictly to User A (`508.28 ms`); Collaborator B & User C received zero private alerts | `backend/tests/test_phase7_code_change_awareness.py`, `backend/tests/test_phase9_evaluation.py`, `src/tests/phase9.unit.test.tsx` |
| **T8** | Restart after code-change banner | New debug session uses latest source code | **PASS** — `restart-debug` rejects unauthorized users (`Permission denied`), starts fresh session containing `EDITED_JS_V2`, clears stale flag cleanly | `backend/tests/test_phase7_code_change_awareness.py` |
| **T9** | Server restart persistence recovery | Documents restored from PostgreSQL persistence | **PASS** — `anyio.CancelScope(shield=True)` ensures snapshot commit on disconnect; clearing in-memory `doc_updates`/`doc_crdts`/`doc_texts` and reconnecting restores full `Y.Text` from `yjs_documents` | `backend/tests/test_phase9_evaluation.py::test_t2_t9_three_users_multifile_and_server_restart_persistence` |
| **T10** | Infinite loop code run | Stopped cleanly by sandbox timeout limit | **PASS (Mocked Sandbox Timeout) / SKIPPED (Live Docker)** — Runner enforces timeout, sets `timed_out=True`, kills container, and cleans workdir; live container test skipped (Docker absent) | `backend/tests/test_execution_sandbox.py::test_sandbox_run_lifecycle_permissions_and_cleanup` |

---

## 3. Measured Quantitative Evaluation Metrics

All metrics below were directly observed from running automated benchmarks (`pytest tests/test_phase9_evaluation.py -v -s`):

| Metric | Observed Result | Measurement Context |
| :--- | :--- | :--- |
| **Two-User Sync Relay Latency (`T1`)** | **Avg: `3.875 ms`** (`min: 2.083 ms`, `max: 5.854 ms`) | `13` WebSocket Yjs binary CRDT frame round-trips over `TestClient` ASGI `/ws/yjs/{project_id}:{file_id}` |
| **Concurrent Users Tested (`T2`)** | **`3` concurrent authenticated editors** (plus multi-client viewer/outsider sessions) | Concurrent connections on 3 separate files (`src/mod_0.js`..`mod_2.js`) |
| **Convergence Success Rate (`T1`, `T2`, `T3`)** | **`100%`** (both backend `pycrdt` WebSocket relay and frontend `yjs` unit merge tests converged cleanly with zero lost edits) | Simultaneous same-line edits + concurrent multi-file edits + offline reconnect merge |
| **Time to Deliver `code-changed` Notification (`T7`)** | **`508.28 ms`** (includes configured `500 ms` server debounce window -> ~`8.3 ms` processing + WS dispatch overhead) | Elapsed from Collaborator B sending Yjs edit frame to Owner A receiving `code-changed` JSON event |
| **Frontend Production Bundle Build** | `2842` modules transformed cleanly in **`4.82s`** | `tsc -b && vite build` |

---

## 4. Remaining Environment Limitations

1. **Docker Engine Not Installed on Windows Host**: Live container execution tests (`test_live_docker_nodejs_execution`, `test_live_docker_cdp_debug_session`) are automatically `SKIPPED` (`2` total in pytest) until Docker Desktop is installed and `codesync-node-sandbox:latest` is built.
2. **Dual-Browser Interactive Authenticated E2E (`e2e/codesync.spec.ts` Test 2)**: Route guard & login screen verification runs and passes (`1 passed`), while the full 2-user live login + collaborative editing + Docker debugging Playwright case is intentionally `skipped` unless two Supabase test account credentials (`CODESYNC_E2E_USER_A_*`, `CODESYNC_E2E_USER_B_*`, `CODESYNC_E2E_PROJECT_URL`) and Docker are supplied.
