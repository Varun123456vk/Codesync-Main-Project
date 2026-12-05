# CodeSync — Implementation Status

## Stack Summary
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4 (Terra palette), Monaco Editor (`@monaco-editor/react`), Yjs (`yjs`, `y-monaco`), Lucide Icons (`lucide-react`)
- **Backend**: FastAPI, SQLAlchemy, PostgreSQL 17, WebSockets (`websockets==15.0.1`), HTTPX (`httpx==0.28.1`), Supabase JWKS/JWT Authentication
- **Sandbox Execution & Debugging**: Docker container runner (`codesync-node-sandbox:latest`), Node.js Inspector + Chrome DevTools Protocol (CDP)

---

## Completed Phases

### Phase 1–4: Foundation, Collaboration, GitHub & Execution Sandbox
- **Authentication & Dashboard**: Supabase email/password authentication and OAuth, strict JWT-derived `owner_id`, user-isolated project listing (`My Projects`, `Shared With Me`, `Recent Projects`), empty dashboard state (`No projects yet`), and GitHub repository sync/import.
- **Real-Time IDE & Collaboration**: Project file tree (`ProjectFile`), Monaco editor bound to Yjs CRDT documents over `/ws/yjs/{project_id}/{file_id}`, project presence/cursor/active-file sync over `/ws/projects/{project_id}`, team invitations, and project settings.
- **Docker Execution Sandbox (`backend/app/execution/`)**: Hardened Docker Node.js execution (`--network=none`, `--user=10001:10001`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--memory=128m`, `--cpus=0.5`, `--pids-limit=64`, `/workspace:ro`) triggered over WebSocket `run_code` and streamed to the IDE `Console`.
- **Legacy Python Debugger**: Isolated `bdb` step debugger in `backend/app/api/routes/debug.py` (`DebugWorkspacePage.tsx`).

### Phase 6: Collaborative Debugging Layer (Completed)
- **Backend CDP & Docker Debug Service (`codesync/backend/app/debugging/`)**:
  - `schemas.py`: Pydantic command and state schemas (`BreakpointInput`, `StartDebugCommand`, `BreakpointCommand`, `SelectStackFrameCommand`, `DebugVariableNode`, `DebugCallFrame`, `DebugBreakpointState`, `DebugSessionStatePayload`).
  - `cdp_client.py`: Async CDP client (`NodeCDPClient`) built on `websockets` handling `Debugger.enable`, `Runtime.enable`, `Runtime.runIfWaitingForDebugger`, `Debugger.setBreakpointByUrl` / `removeBreakpoint`, `Debugger.resume` / `pause` / `stepOver` / `stepInto` / `stepOut`, and recursive `Runtime.getProperties` variable extraction (`max_depth=2`) for objects/arrays/primitives.
  - `docker_debug_manager.py`: `DockerDebugManager`, `build_docker_debug_command`, `normalize_container_url_to_rel_path`, `build_cdp_url_regex` managing hardened sandboxed containers (`node --inspect-brk=0.0.0.0:9229` bound to `127.0.0.1:<port>:9229`), container stdout/stderr streaming, breakpoint synchronization (1-based UI <-> 0-based CDP), stack frame variable inspection, owner-only session control checks, and automatic teardown on stop or owner disconnect.
- **Backend WebSocket & Presence Integration**:
  - `backend/app/services/collab_manager.py`: Tracks `project_socket_users` per project WebSocket room so owner disconnect only tears down the debug session when the owner's last active socket closes.
  - `backend/app/api/routes/ws.py`: Handles `start-debug`, `stop-debug`, `continue`, `pause`, `step-over`, `step-into`, `step-out`, `set-breakpoint`, `remove-breakpoint`, `select-stack-frame`; emits `debug-started`, `debug-stopped`, `debug-paused`, `debug-resumed`, `breakpoint-updated`, `variables-updated`, `call-stack-updated`, `debug-console-output`, `debug-error`, and `debug-session-status`.
- **Frontend Collaborative Debugging UI**:
  - `codesync/frontend/src/types/index.ts`: Added CDP state types (`CdpVariableNode`, `CdpCallFrame`, `CdpBreakpoint`, `CdpDebugStatus`, `CdpDebugSessionState`, `CdpDebugConsoleEntry`).
  - `codesync/frontend/src/components/ide/VariablesPanel.tsx`: Expandable tree inspector displaying variable name, type badge, value, and nested object/array children.
  - `codesync/frontend/src/components/ide/CallStackPanel.tsx`: Interactive call stack frame list (`function_name`, `file_path:line`) with owner-only selection gating.
  - `codesync/frontend/src/components/ide/CollaborativeCodeEditor.tsx`: Gutter click handler for breakpoints using `onToggleBreakpointRef` plus active paused execution line highlight.
  - `codesync/frontend/src/pages/IdePage.tsx`: Integrated toolbar controls (`Start Debugging`, `Continue`, `Pause`, `Step Over`, `Step Into`, `Step Out`, `Stop`), `Collaborators` | `Debugger` right sidebar tabs, read-only collaborator observer banner, separate `Console` (Run) vs `Debug Console` + `Problems` bottom panel tabs, and bidirectional breakpoint syncing.

### Phase 7: Code-Change Awareness During Debugging (Completed)
- **Server-Side Yjs Tracking & Targeted Delivery (`codesync/backend/app/services/collab_manager.py`, `ws.py`)**:
  - Added `pycrdt==0.14.13` to maintain live server-side `pycrdt.Doc` (`Text('monaco')`) state from Yjs sync/update frames on `/ws/yjs/{room_id}` while preserving raw Yjs peer relay.
  - Added `send_to_project_user` and `exclude_user_id` support in `CollaborationManager` so private `code-changed` and `debug-session-stale` notifications target only the debugging session owner (`owner_user_id`), while collaborators still see general session status.
- **Source Version Snapshot, Debounced Change Detection & Actions (`docker_debug_manager.py`, `schemas.py`, `files.py`)**:
  - Captures SHA-256 hashes (`compute_sha256`) and source contents per `file_id` + relative `file_path` when a debug session starts or restarts.
  - Debounces incoming Yjs / REST file updates per `(session_id, file_id)` by ~500 ms (`debounce_seconds=0.5`), ignores unchanged hashes, emits `code-changed` + `debug-session-stale` (including affected file, editor identity, timestamp, and `difflib` changed line range) on divergence, and clears stale state with `debug-session-fresh` when reverted to the captured hash.
  - Added authenticated WebSocket handlers for `restart-debug` (owner-only, validates Docker/bundle before stopping existing session, clears stale warning only after successful restart, emits `debug-session-restarted`), `refresh-source-view` (`source-view-refreshed` without restarting or clearing stale state), and `dismiss-code-change-notification`.
- **Frontend Banner & Debugger Status UI (`CodeChangeBanner.tsx`, `IdePage.tsx`, `types/index.ts`)**:
  - Added non-blocking Terra-styled `CodeChangeBanner` displaying `"Code changed since this debug session started. Execution state may belong to an older version."`, affected file name, modifier identity, changed line range, `Stale` badge, and **Restart Debugging**, **Refresh View** (preserves unsaved `dirtyFileIds` edits), and **Dismiss** buttons.
  - Updated Debugger sidebar status indicator to show `Stale` (`amber`) cleanly alongside `Running` / `Paused` / `Stopped`.

### Phase 8: Polish and Reliability (Completed)
- **Backend Security, Rate Limiting & Error Handling (`security_middleware.py`, `config.py`, `main.py`)**:
  - Added pure-ASGI `SecurityHeadersMiddleware` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`).
  - Added sliding-window per-IP `RateLimitMiddleware` (`429` + `Retry-After`) across `/api/*` endpoints (configurable limits for general, auth, and execution routes; exempts `/health` and WebSocket upgrades).
  - Configured explicit CORS methods/headers and consistent JSON error handlers (`detail`, `error_code`, `status_code`) for HTTP exceptions, 422 validation errors, and 500 internal errors.
- **File Upload & WebSocket Heartbeat (`files.py`, `ws.py`, `api.ts`, `ProjectExplorer.tsx`)**:
  - Added `POST /api/projects/{project_id}/files/upload` (`MemberRole.EDITOR`, 1 MB size cap, UTF-8 text validation, traversal protection, `revision_updated` broadcast, and Phase 7 debug alert forwarding) plus Explorer upload controls & empty/error states.
  - Added `ping` -> `pong` WebSocket heartbeat on `/ws/projects/{project_id}` and exponential-backoff auto-reconnect + offline/reconnecting banner in `IdePage.tsx`.
- **Frontend Shortcuts, Theme, Loading/Error States & Responsive Drawer (`IdePage.tsx`, `TeamWorkspacePage.tsx`, `ChangesPage.tsx`)**:
  - Added keyboard shortcuts (`Ctrl/Cmd+S`, `Ctrl/Cmd+Enter`, `F5`, `Shift+F5`, `F6`, `F10`, `F11`, `Shift+F11`) with a shortcuts reference modal.
  - Added Dark / Light editor theme toggle (`codesync-terra-dark` / `codesync-terra-light`), mobile/tablet right panel drawer toggle (`lg:hidden`), and explicit loading & retryable error banners across IDE, Team Workspace, and Changes pages.

### Phase 9: Testing and Evaluation (Completed)
- **T1–T10 Verification & Benchmark Suite (`codesync/backend/tests/test_phase9_evaluation.py`)**:
  - Covers simultaneous same-line concurrent edits (`T1`), 3-user multi-file editing (`T2`), server restart Yjs document restoration from `yjs_documents` (`T9`), and `code-changed` notification delivery latency (`T7`).
  - Hardened `yjs_document_ws` disconnect cleanup in `backend/app/api/routes/ws.py` with `anyio.CancelScope(shield=True)` + debounced snapshot persistence so rapid disconnects never cancel PostgreSQL commits mid-flight.
- **Frontend Unit & Dual-Browser Playwright E2E Suites (`codesync/frontend/`)**:
  - Added `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`, and `@playwright/test`.
  - Created `src/tests/phase9.unit.test.tsx` (`npm.cmd test`: 3/3 passed) and `e2e/codesync.spec.ts` (`npm.cmd run test:e2e`: 1 passed, 1 credential-gated test skipped).
- **Test Report (`codesync/docs/test-report.md`)**:
  - Recorded complete `T1`–`T10` verification matrix and quantitative evaluation measurements (`3.875 ms` avg sync latency, `3` concurrent users / `100%` convergence, `508.28 ms` `code-changed` notification latency).

### Owner-Controlled Project Collaboration & Access Management (Completed)
- **PostgreSQL Schema & Alembic Migration (`9a3f8c2d1e04_owner_controlled_invitations.py`)**:
  - Added `invited_by` foreign key to `project_members` alongside `(project_id, user_id)` unique constraint.
  - Migrated `invitations` to `project_invitations` storing `invited_email`, `assigned_role`, SHA-256 `invitation_token_hash` (single-use; never stored in plaintext), `status` (`pending` / `accepted` / `declined` / `revoked` / `expired`), `invited_by`, `accepted_at`, `created_at`, and `expires_at`.
- **Single-Use Cryptographic Invitation Workflow (`invitation_service.py`, `invitations.py`, `projects.py`, `supabase_auth.py`)**:
  - Removed automatic login invitation claiming and automatic membership insertion so invitees must explicitly preview and accept via single-use links or `/api/invitations/me`.
  - Added `GET /api/projects/{id}/invitations`, `POST /api/projects/{id}/invitations/{inv_id}/resend`, `DELETE /api/projects/{id}/invitations/{inv_id}` (revoke), `POST /api/projects/{id}/transfer-ownership`, `GET /api/invitations/me`, `GET /api/invitations/preview`, `POST /api/invitations/{id}/accept`, and `POST /api/invitations/{id}/decline`, plus SMTP delivery when configured or copyable single-use invite link fallback and `RATE_LIMIT_INVITE_PER_MINUTE` sliding-window protection.
  - Enforced real-time WebSocket revocation (`collab_manager.kick_user_from_project`, close code `4403`) when a member is removed.
- **Frontend Collaboration & Invitation UI (`InviteCollaboratorModal.tsx`, `InvitationAcceptPage.tsx`, `ConfirmDialog.tsx`, `authRedirect.ts`, Dashboard / IDE / Team Workspace)**:
  - Preserved `?redirect=` targets across `/login`, `/register`, `/auth/callback`, and `PublicOnlyRoute` so unauthenticated invitees return to `/invitations/accept` after sign-in or signup.
  - Added `"Invite Collaborator"` controls on Dashboard project cards, IDE header/panel, and Team Workspace, plus `My Projects` / `Shared With Me` views, incoming invitations banners, `Pending` & `Accepted` invitations tables with expiry/resend/revoke/copy link, ownership transfer controls, and `ConfirmDialog` prompts.

### Complete Navigation, Email Delivery, Real-Time Notifications & Team Management Fix (Completed)
- **Database Schema & Alembic Migration (`b4d9f1c2e780_nav_notif_activity_delivery.py`)**:
  - Added `notifications`, `activity_events`, and `project_recent_access` tables alongside `users.preferences` (JSON settings) and `project_invitations` delivery-tracking fields (`email_delivery_status`, `email_provider`, `email_provider_id`, `email_delivery_error`, `email_sent_at`).
- **Sidebar Navigation, Recent Projects & Persisted Settings (`WorkspaceShell.tsx`, `SettingsPage.tsx`, `DashboardPage.tsx`, `auth.py`, `supabase_auth.py`)**:
  - Wired all 6 sidebar links (`Dashboard`, `My Projects`, `Shared With Me`, `Recent Projects`, `Team Members`, `Settings`) with React Router history sync, added real per-user `POST /api/projects/{id}/open` recent-access tracking, displayed Owner Name / Assigned Role / Updated Date on `Shared With Me` cards, added `ConfirmDialog` for Dashboard project deletion, and added `/settings` backed by `PATCH /api/auth/me` (preventing stale JWT metadata from overwriting custom saved user names).
- **Email Delivery & Real-Time Notification Bell (`invitation_service.py`, `notifications.py`, `ws.py`, `collab_manager.py`)**:
  - Implemented Resend HTTPS API and SMTP invitation delivery with clean HTML & text templates (`"You're invited to collaborate on CodeSync"`), real delivery/error status reporting (never falsely claiming sent when unconfigured), and `POST /api/webhooks/resend` delivery/bounce webhook updates.
  - Added persistent `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`, and authenticated WebSocket `/ws/notifications` pushing live bell notifications and computing real online/offline presence (`POST /api/auth/ping` + socket tracking).
- **Team Members Actions & Real Activity Feed (`TeamWorkspacePage.tsx`, `workspace_events.py`)**:
  - Implemented contextual row Actions menu (**View Profile**, **Change Role** modal, **Manage Project Access** per-project modal, **Remove Member** confirmation) and replaced synthetic activity with persisted `activity_events` (`GET /api/workspace/activity`, View All history modal, and explicit empty state).

### Global Loading States, Navigation Feedback & Interaction Animations (Completed)
- **Reusable Terra Loading System (`LoadingStates.tsx`, `LoadingContext.tsx`, `TerraUI.tsx`, `theme.css`)**:
  - Created 12 reusable Terra loading, skeleton, empty, and error primitives (`PageProgressBar`, `PageLoading`, `ButtonLoader`, `InlineLoader`, `SkeletonCard`, `SkeletonTable`, `SkeletonAvatar`, `SkeletonProjectExplorer`, `EditorLoading`, `GitHubLoading`, `EmptyState`, `ErrorState`) with accessible `role="progressbar"`, `role="status"`, `role="alert"`, `aria-busy`, `terra-skeleton` shimmer keyframes, `terra-pressable` active press feedback, keyboard `:focus-visible` outlines, and `@media (prefers-reduced-motion: reduce)` support.
  - Implemented `LoadingProvider` (`120 ms` anti-flicker debounce, automatic route-settle completion, and `8000 ms` failsafe timeout) plus native `loading` / `loadingText` / `aria-busy` props on `PrimaryButton` and `SecondaryButton`.
- **Full-App Loading, Action & Error Integration**:
  - Wired navigation guards, duplicate-submission prevention, contextual button labels (`Signing in...`, `Creating account...`, `Creating project...`, `Sending invitations...`, `Starting...`, `Initializing...`, `Restarting...`, `Refreshing...`, `Applying...`), workspace skeletons (`DashboardPage`, `TeamWorkspacePage`, `ProjectExplorer`, `GitHubRepositoriesSection`), IDE file-switch feedback, debugger activity indicators, and retryable `ErrorState` banners across `App.tsx`, `WorkspaceShell.tsx`, `LoginPage.tsx`, `RegisterPage.tsx`, `CreateProjectModal.tsx`, `InviteCollaboratorModal.tsx`, `ConfirmDialog.tsx`, `InvitationAcceptPage.tsx`, `SettingsPage.tsx`, `ChangesPage.tsx`, `CodeChangeBanner.tsx`, `IdePage.tsx`, and `DebugWorkspacePage.tsx`.

### Branded Animated CodeSync Logo Loader (Completed)
- **Branded Components (`CodeSyncLoader.tsx`, `CodeSyncInlineLoader.tsx`, `theme.css`)**:
  - Built `CodeSyncLoader` (`message`, `subtitle`, `fullscreen`, `overlay`, `size`, `dark`) featuring the official standalone `/logo-mark.png` logo inside orbiting green/blue synchronization arrow arcs, smooth `480 ms` logo entrance, `1.8 s` breathing pulse, animated `CodeSync` wordmark, hairline Terra progress track, and reduced-motion accessibility support.
  - Built compact `CodeSyncInlineLoader` (`message`, `size`, `dark`) and connected `CODESYNC_LOADING_MESSAGES` across application startup (`"Initializing CodeSync..."`), Supabase auth & OAuth callbacks (`"Verifying your session..."`), dashboard loading (`"Loading your workspace..."`), project & IDE initialization (`"Preparing your project..."` / `"Synchronizing shared documents..."`), GitHub fetching/import (`"Fetching your repositories..."` / `"Importing repository..."`), and debugging initialization (`"Initializing debugging session..."`), with `showBrandedLoader` / `hideBrandedLoader` failsafe guards in `LoadingContext.tsx`.

### Complete IDE Functionality & GitHub Complete Repository Import (Completed)
- **PostgreSQL & Project Storage Upgrade (`f8a1c3d5e902_ide_folders_binary_storage.py`, `models/file.py`, `project_storage.py`)**:
  - Added `parent_dir`, `file_type` (`text` | `binary` | `folder`), `file_size`, `storage_path`, and `mime_type` to `files`, backed by `project_storage.py` managing binary asset persistence (`storage/projects/{project_id}/blobs/...`, `GET /api/projects/{id}/files/{file_id}/raw`) and synchronized sandboxed workspaces (`storage/workspaces/{project_id}/`).
- **Explorer Operations & Real-Time Folder Sync (`files.py`, `ProjectExplorer.tsx`, `IdePage.tsx`, `CollaborativeCodeEditor.tsx`)**:
  - Enabled complete **New File** dialog (target directory + extension validation + auto-open in Monaco), **New Folder** dialog (`POST /api/projects/{id}/folders`), **Refresh** (`filesApi.list` without page reload), **Collapse All**, **Search Files**, recursive **Rename** and **Delete** (with `ConfirmDialog`), binary image preview, `jumpToLine` navigation, and real-time WebSocket broadcasts (`file_created`, `folder_created`, `file_renamed`, `file_deleted`, `folder_deleted`).
- **Complete GitHub Repository Import (`github_service.py`, `routes/github.py`, `DashboardPage.tsx`, `GitHubRepositoriesSection.tsx`)**:
  - Switched repository import to complete archive extraction (`GET /repos/{full_name}/zipball/{branch}`, falling back gracefully to recursive Git Trees + Blobs), raising limits to `1000` files / `2 MB` source / `4 MB` supported binary assets, removing fake `README.md`-only fallbacks on failures, and adding real 6-step tracked progress (`POST /integrations/github/repositories/{id}/import/start` + `GET /integrations/github/imports/{job_id}`).
- **Sandboxed Terminal, File Execution Validation, Output, Problems & Debug Console (`workspace_runner.py`, `runs.py`, `sandbox_manager.py`, `files.py`, `IdePage.tsx`)**:
  - Built isolated OS subprocess workspace terminal (`WS /ws/projects/{id}/terminal`, `POST /api/projects/{id}/terminal/exec`, `POST /api/projects/{id}/terminal/stop`) enforcing workspace root jailing, stripped environment without secrets, `pwd`/`ls`/`cd`/`cat`/`mkdir`/`touch`/`python`/`node`/`npm`/`npx`, and process-tree Stop; rejected documentation execution (`"This file is documentation and cannot be executed."`); separated **Terminal**, **Output**, **Problems** (real `POST /diagnostics` + runtime traceback click-to-jump), and **Debug Console** (expression evaluation & active-session gating) in an expandable, drag-resizable bottom panel.

---

## Verification & Environment Status
- **Backend Automated Test Suite** (`.\venv\Scripts\pytest.exe -v --tb=short` in `codesync/backend`): `25 passed, 2 skipped, 1 warning in 113.70s` (including `test_ide_github_terminal.py`: 3/3 passed covering Explorer folders, recursive rename/delete, binary assets, diagnostics, terminal `pwd`/`ls`/`cd`/escape-block/`python`/`node`/`stop`, zipball GitHub import, and 2-user real-time WS events; 2 skipped tests require Docker Engine).
- **Live GitHub Zipball Extraction Check**: Verified `GET https://api.github.com/repos/Varun123456vk/front-End-design/zipball/main` (`HTTP 200`, `9` real files extracted, `0` skipped).
- **Frontend Verification**: `npm.cmd test -- --run` (`3 files, 12 passed`: `ideFunctional.test.tsx` 2/2 + `loadingStates.test.tsx` 7/7 + `phase9.unit.test.tsx` 3/3), `npm.cmd run lint` (`0 errors`, `42 warnings` across 46 files), `npm.cmd run build` (`tsc -b && vite build`, `2851 modules transformed`, built in `5.99s`), `npm.cmd run test:e2e` (`1 passed, 1 credential-gated skipped`).
- **Live Services Verified Running**: PostgreSQL 17 (`127.0.0.1:5432`), FastAPI backend (`http://127.0.0.1:8000/health` -> `200`), Vite frontend (`http://localhost:5173`).
- **Environment Limitation**: Docker CLI / Docker Engine is not installed on the current Windows host, so live Docker container execution and interactive live CDP debugging sessions remain blocked by host Docker unavailability until Docker Desktop is installed and `codesync-node-sandbox:latest` is built.

---

### Supabase Auth Invite Collaborator & Email Integration Fix (Completed)
- **Database Schema & RLS (`c7e2b9a4d510_workspace_invitations_supabase.py`)**: Added `workspace_id`, `assigned_project_ids`, `invited_supabase_user_id` to `project_invitations` and created `workspace_members` with Supabase RLS policies.
- **Supabase Admin `inviteUserByEmail` (`invitation_service.py`, `invitations.py`, `projects.py`)**: Integrated backend-only `SUPABASE_SERVICE_ROLE_KEY` calls to `POST {SUPABASE_URL}/auth/v1/invite` (`redirect_to=/auth/callback?redirect=/invitations/accept?token=...`), supporting workspace-level and project-assigned invitations, existing user handling, duplicate pending conflict protection (`409`), single-use token validation, acceptance/rejection/cancellation/resend, and real-time Team Directory / Statistics synchronization.
- **Frontend Workspace & Modal (`TeamWorkspacePage.tsx`, `InviteCollaboratorModal.tsx`)**: Unblocked the **Invite Collaborator** button for workspace owners even with `0` projects, added `Editor` / `Viewer` role selection, optional project assignment, validation, and real-time refresh via `/ws/notifications`.

---

### Official Gmail SMTP Integration & Professional Email System (Completed)
- **Secure Gmail SMTP Service (`smtp_service.py`, `config.py`, `backend/.env.example`)**: Implemented FastAPI SMTP delivery for `CodeSync Team <codesync.workspace@gmail.com>` over `smtp.gmail.com:587` (`STARTTLS`, Gmail App Password via `SMTP_PASSWORD`), with `Reply-To`, HTML + plain-text + attachment support, bounded 12s timeouts, transient retry handling (never retrying `SMTPAuthenticationError`), and automatic credential redaction in errors/logs.
- **Unified Terra Email Templates (`email_templates.py`)**: Created one responsive table-based inline-CSS Terra email layout with plain-text fallback for Workspace Invitation, Invitation Accepted, Invitation Rejected/Cancelled, Project Collaboration Notification, and Account Security Notification.
- **Single-Channel Invitation Delivery & Admin SMTP Controls (`invitation_service.py`, `invitations.py`, `admin_email.py`, `SmtpStatusCard.tsx`)**: Replaced Resend and Supabase Admin `/auth/v1/invite` calls with Gmail SMTP so Supabase Auth remains dedicated to user auth/reset without duplicate invitation emails, and added workspace-admin-only `GET /api/admin/email/status` and `POST /api/admin/email/test` endpoints + Settings UI card.
