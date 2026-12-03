# CodeSync — Real-Time Collaborative Cloud IDE with Synchronized Debugging

CodeSync is a real-time collaborative cloud IDE built with **React**, **TypeScript**, **Vite**, **Tailwind CSS** (Terra design system), **Monaco Editor**, **Yjs** (`y-monaco` + `y-websocket`), **FastAPI**, and **PostgreSQL**.

---

## Implemented Screens & Routes

| Screen | Route | Description |
| :--- | :--- | :--- |
| **1. Login** | `/login` | Two-column Terra layout with Supabase email/password sign-in, Forgot Password modal, Google OAuth button, and session persistence. |
| **2. Registration** | `/register` | Two-column layout with capability cards, mesh topology snapshot, Supabase `signUp()` with `full_name` metadata, password strength meter, and email verification handling. |
| **Auth Callback & Reset** | `/auth/callback`, `/reset-password` | Handles Supabase OAuth/email confirmation redirects and password recovery updates. |
| **3. Projects Dashboard** | `/dashboard` | Workspace sidebar, search, welcome banner, live statistics tiles, filter/sort/grid-list controls, project cards, recent activity, and workspace info. |
| **4. Create Project** | `/projects/new` (modal) | 3-step modal over Dashboard: Project Info & icon picker, Language & Template selection, Private/Shared visibility & collaborator invite chips. |
| **5. Main Collaborative IDE** | `/projects/:projectId/ide` | Light Terra shell with dark green-black Monaco Editor, Yjs CRDT + awareness cursors, Explorer tree, file tabs, live Collaborators & Activity panel, and isolated Python execution Terminal. |
| **6. Collaboration Workspace** | `/workspace/team` | Team directory table with search/filters, Member Profile drawer, role updates/removal, Pending Invitations (resend/cancel), and Roles & Permissions Matrix. |
| **7. Debugging Workspace** | `/projects/:projectId/debug` | Isolated Python `bdb` step-through debugger with Start/Continue/Pause/Step Over/Step Into/Step Out/Restart/Stop, breakpoints gutter, local/global variables, watch expressions, call stack, and interactive debug console. |
| **8. Code-Change Notification** | `/projects/:projectId/changes` | Source-revision awareness modal & side-by-side diff comparing the active debug session snapshot against the latest shared revision, with Continue or Restart Debugging actions. |

---

## Prerequisites

- **Node.js** v18+ (tested on `v26.14.0`)
- **Python** 3.10+ (tested on `3.13.9`)
- **PostgreSQL** 17 running on `127.0.0.1:5432` (database `codesync`, user `postgres`, password `codesync123`, or configure `.env`)
- **Docker Engine / Docker Desktop** *(required for live Node.js sandbox container execution; see [DOCKER_SANDBOX.md](./DOCKER_SANDBOX.md))*

---

## Setup & Startup Commands

### 1. Environment Configuration
1. Copy `codesync/.env.example` to `codesync/.env` and set your PostgreSQL and Supabase JWKS settings (`SUPABASE_URL`, `SUPABASE_ISSUER`, `SUPABASE_JWKS_URL`).
2. Copy `codesync/frontend/.env.example` to `codesync/frontend/.env` and set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`.
3. See [SUPABASE_SETUP.md](./SUPABASE_SETUP.md) for Supabase Dashboard redirect URLs and provider configuration.

### 2. Backend Setup & Startup
```powershell
cd "codesync\backend"
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt

# Apply database migrations
.\venv\Scripts\alembic.exe upgrade head

# Seed initial workspace data (demo user: varun@example.com / CodeSync123!)
.\venv\Scripts\python.exe seed.py

# Start FastAPI backend & WebSocket server
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
- Backend API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 3. Frontend Setup & Startup
```powershell
cd "codesync\frontend"
npm.cmd install
npm.cmd run dev -- --port 5173
```
- Frontend IDE: `http://localhost:5173`

### 4. Running Automated Backend Tests
```powershell
cd "codesync\backend"
.\venv\Scripts\pytest.exe -v
```
