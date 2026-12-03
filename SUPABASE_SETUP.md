# CodeSync — Supabase Authentication Integration Guide

This guide details the complete configuration required in the **Supabase Dashboard** and how to run and test the authentication workflow in **CodeSync**.

---

## 1. Supabase Project Setup

1. Sign in to [Supabase](https://supabase.com) and click **New project**.
2. Set your Project Name (e.g. `codesync-cloud`).
3. Set a strong database password and select the region closest to your developers.
4. Once provisioned, navigate to **Project Settings** > **API**.

---

## 2. Environment Variables Configuration

Copy `codesync/frontend/.env.example` to `codesync/frontend/.env` and supply your project credentials:

```bash
# codesync/frontend/.env
VITE_SUPABASE_URL=https://<your-project-ref>.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=<your-publishable-or-anon-key>
VITE_API_URL=http://127.0.0.1:8000/api
VITE_WS_URL=ws://127.0.0.1:8000
```

And in `codesync/.env`:

```bash
# Backend Supabase JWKS Verification
SUPABASE_URL=https://<your-project-ref>.supabase.co
SUPABASE_ISSUER=https://<your-project-ref>.supabase.co/auth/v1
SUPABASE_JWKS_URL=https://<your-project-ref>.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_AUDIENCE=authenticated
# Optional fallback only if using legacy symmetric HS256 JWTs:
SUPABASE_JWT_SECRET=
```

> **Security Note:** Never expose the `service_role` key or database password in frontend environment files.

---

## 3. Email Authentication & Redirect URLs

In the Supabase Dashboard:

1. Go to **Authentication** > **Providers** > **Email**.
2. Ensure **Enable Email provider** is turned **ON**.
3. Toggle **Confirm email**:
   - If enabled: New registrations will be instructed to check their inbox. Once confirmed, they are redirected to `/auth/callback`.
   - If disabled (optional for local rapid testing): Registrations sign in and create active sessions immediately.
4. Go to **Authentication** > **URL Configuration**:
   - **Site URL**: `http://localhost:5173`
   - **Redirect URLs**: Add the following:
     - `http://localhost:5173/auth/callback`
     - `http://localhost:5173/reset-password`
     - `http://localhost:5173/**`
     - `http://127.0.0.1:5173/auth/callback`
     - `http://127.0.0.1:5173/reset-password`

---

## 4. Google OAuth Setup (Optional)

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Create an **OAuth 2.0 Client ID** under **APIs & Services** > **Credentials**.
3. Set the application type to **Web application**.
4. In **Authorized redirect URIs**, add your Supabase redirect URI:
   `https://<your-project-ref>.supabase.co/auth/v1/callback`
5. Copy the **Client ID** and **Client Secret**.
6. In Supabase Dashboard, go to **Authentication** > **Providers** > **Google**:
   - Turn **ON** Google provider.
   - Paste the **Client ID** and **Client Secret**.
   - Click **Save**.

---

## 5. Architecture & Flow Overview

```
               ┌────────────────────────────────────────────────────────┐
               │                  CodeSync Frontend                      │
               │  - LoginPage (/login)                                  │
               │  - RegisterPage (/register)                            │
               │  - ResetPasswordPage (/reset-password)                 │
               │  - AuthCallbackPage (/auth/callback)                   │
               └───────────────┬────────────────────────┬───────────────┘
                               │                        │
                     Supabase  │                        │ Axios API Client
                     Auth SDK  │                        │ (Bearer <access_token>)
                               ▼                        ▼
                ┌───────────────────────┐    ┌───────────────────────────┐
                │   Supabase Auth API   │    │      FastAPI Backend      │
                │  - signUp()           │    │ - Token Verification      │
                │  - signInWithPassword │    │   (JWKS / HMAC / UserAPI) │
                │  - signInWithOAuth    │    │ - User Profile Syncing    │
                │  - resetPassword      │    │ - /api/me & Protected APIs│
                └───────────────────────┘    └─────────────┬─────────────┘
                                                           │
                                                           ▼
                                             ┌───────────────────────────┐
                                             │    PostgreSQL Database    │
                                             │ - users (supabase_user_id)│
                                             │ - projects & files        │
                                             └───────────────────────────┘
```

---

## 6. Running the Application

### 1. Launch FastAPI Backend
```powershell
cd codesync\backend
.\venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Launch Vite Frontend
```powershell
cd codesync\frontend
npm run dev
```
Open `http://localhost:5173/login` in your browser.

---

## 7. Automated Test Suite

Run the backend test suite:
```powershell
cd codesync\backend
.\venv\Scripts\python.exe -m pytest
```
Verifies:
- End-to-end authentication flow.
- Supabase token decoding and claims verification.
- Automatic CodeSync user profile provisioning.
- Token expiration and invalid token rejection (HTTP 401).
- Unauthenticated request prevention.

