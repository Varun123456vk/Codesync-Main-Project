# CodeSync — Real-Time Collaborative Cloud IDE with Synchronized Debugging

**CodeSync** is a full-stack, real-time collaborative cloud Integrated Development Environment (IDE) with synchronized debugging, role-governed project sharing, live developer presence, isolated code execution, and backend-guarded Google Gemini AI assistance.

---

## Key Features

- **Real-Time CRDT Collaboration**: Lock-free concurrent code editing powered by **Monaco Editor**, **Yjs** (`y-monaco` + `y-websocket`) on the client, and **`pycrdt`** rooms in FastAPI (`collab_manager.py`), with remote cursors, selections, and active-file awareness.
- **Refined Three-Panel IDE Workspace**: Terra-themed UI featuring a compact header (`64–72px`) with grouped actions, collapsible left **Explorer**, spacious central **Monaco Editor**, resizable bottom **Terminal / Output / Problems / Debug Console / Preview** dock, and a focused two-tab right sidebar (**Collaborators** and **AI Assistant**).
- **Isolated Execution & Synchronized Debugging**: Runs Python scripts inside clean temporary workdirs with stripped environment variables (`debugger_service.py` + `IsolatedBdb` in `debug_worker.py`) and supports breakpoints, stepping, call stack, variables, watch expressions, and source-divergence awareness. Optional Docker Engine integration supports containerized Node.js / CDP execution (see [DOCKER_SANDBOX.md](./DOCKER_SANDBOX.md)).
- **Secure Project Sharing & RBAC**: Four-tier Role-Based Access Control (**Owner**, **Admin**, **Editor**, **Viewer**), cryptographically random single-use invitation tokens stored as **SHA-256** hashes (`invitation_service.py`), SMTP email delivery, real-time WebSocket notifications, and **18 Row-Level Security (RLS) tables** in `supabase/rls_policies.sql`.
- **Google Gemini AI Assistant**: Backend-only `google-genai` SDK integration (`gemini_client.py` + `planner.py`) with project-manifest context awareness, structured architecture planning, per-user token tracking, and automatic `GEMINI_API_KEY` redaction.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS (Terra theme), Monaco Editor, Yjs, Lucide React, Three.js |
| **Backend** | Python 3.11+, FastAPI, Uvicorn (ASGI), SQLAlchemy Async, `asyncpg`, `pycrdt`, PyJWT, Pydantic v2, `psutil` |
| **Database & Auth** | PostgreSQL 17 (18 RLS-protected tables), Supabase Auth / JWT verification |
| **AI Integration** | Official Google Gen AI Python SDK (`google-genai`) |
| **Testing** | Vitest (Frontend), Pytest (Backend) |

---

## Implemented Screens & Routes

| Screen | Route | Description |
| :--- | :--- | :--- |
| **Landing Portal** | `/` | Terra-styled SaaS landing page with interactive Three.js 3D showcase and session-aware navigation. |
| **Login** | `/login` | Two-column layout with email/password sign-in, Forgot Password modal, Google OAuth, and session persistence. |
| **Registration** | `/register` | Account creation with `full_name` metadata, password strength meter, and email verification handling. |
| **Auth Callback & Reset** | `/auth/callback`, `/reset-password` | Handles OAuth/email confirmation redirects and password recovery updates. |
| **Invitation Acceptance** | `/invitations/accept` | Verifies single-use SHA-256 invitation tokens and creates project memberships. |
| **Projects Dashboard** | `/dashboard` | Workspace sidebar, search, live statistics cards, filter/sort/grid-list controls, project cards, and recent activity timeline. |
| **Create Project** | `/projects/new` (modal) | Multi-step creation dialog for project metadata, language/template, and visibility/invites. |
| **Main Collaborative IDE** | `/projects/:projectId/ide` | Three-panel IDE with Explorer, Monaco + Yjs CRDT editor, Collaborators & AI Assistant right sidebar, and resizable execution/debug bottom panel. |
| **Collaboration Workspace** | `/workspace/team` | Team directory, member profile drawer, role updates/removal, pending invitations, and permissions matrix. |
| **Debugging Workspace** | `/projects/:projectId/debug` | Synchronized debugging controls, breakpoints, variables, watch expressions, call stack, and debug console. |
| **Code-Change Awareness** | `/projects/:projectId/changes` | Snapshot vs. latest shared revision diff viewer with Continue or Restart Debugging actions. |
| **Settings** | `/settings` | User profile, theme preferences, and connected integration settings. |

---

## Prerequisites

- **Node.js** v18+ (tested on `v26.14.0`)
- **Python** 3.10+ (tested on `3.13.9`)
- **PostgreSQL** 17 running on `127.0.0.1:5432` (database `codesync`)
- **Docker Engine / Docker Desktop** *(optional; required only for live containerized Node.js / CDP sandbox execution — see [DOCKER_SANDBOX.md](./DOCKER_SANDBOX.md))*

---

## Setup & Startup

### 1. Environment Configuration
1. Copy `codesync/.env.example` to `codesync/.env` and configure PostgreSQL, Supabase JWT/JWKS, SMTP, and `GEMINI_API_KEY` placeholders (never commit live `.env` secrets).
2. Copy `codesync/frontend/.env.example` to `codesync/frontend/.env` and set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`.
3. See [SUPABASE_SETUP.md](./SUPABASE_SETUP.md) for Supabase Dashboard redirect URLs and RLS setup (`supabase/rls_policies.sql`).

### 2. Backend Setup & Startup
```powershell
cd "codesync\backend"
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt

# Apply database migrations
.\venv\Scripts\alembic.exe upgrade head

# Start FastAPI backend & WebSocket server
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
- Backend API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 3. Frontend Setup & Startup
```powershell
cd "codesync\frontend"
npm.cmd install
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```
- Frontend App: `http://127.0.0.1:5173`

---

## Verification & Testing

### Backend (Pytest)
```powershell
cd "codesync\backend"
.\venv\Scripts\pytest.exe -v
```
*(Note: `test_live_docker_cdp_debug_session` in `test_collaborative_debug_cdp.py` is skipped when Docker Engine is not installed on the host.)*

### Frontend (TypeScript, Build & Vitest)
```powershell
cd "codesync\frontend"
npm.cmd run build
npx vitest run
```
