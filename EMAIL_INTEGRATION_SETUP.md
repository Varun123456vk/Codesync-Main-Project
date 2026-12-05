# CodeSync — Complete Email Integration Setup Guide
## Google Gmail OAuth 2.0 + Microsoft Outlook (Graph API) OAuth 2.0

---

## 1. System Architecture

CodeSync's Email Integration lets every authenticated CodeSync user connect their own **Google Gmail** and/or **Microsoft Outlook** mailbox inside **Settings → Integrations → Email Accounts**, without replacing Supabase Authentication.

```
┌───────────────────────────┐       Bearer <Supabase JWT>       ┌────────────────────────────────────┐
│  CodeSync React Frontend  │ ──────────────────────────────────▶ │         CodeSync FastAPI           │
│  Settings → Integrations  │                                     │ /api/integrations/email/*          │
│  EmailComposer / InboxView│ ◀──── Redirect back / JSON ──────── │ - OAuth 2.0 CSRF/PKCE state store  │
└───────────────────────────┘                                     │ - Fernet AES-CBC+HMAC token vault  │
                                                                  │ - Gmail & MS Graph API clients     │
                                                                  └──────────────┬─────────────────────┘
                                                                                 │
                 ┌───────────────────────────────────────────────────────────────┼──────────────────────────┐
                 ▼                                                               ▼                          ▼
┌─────────────────────────────────┐                           ┌──────────────────────────────────┐  ┌─────────────────┐
│     Google Identity & Gmail     │                           │    Microsoft Entra & Graph API   │  │ PostgreSQL + RLS│
│ accounts.google.com / gmail.v1  │                           │ login.microsoftonline / graph v1 │  │email_integrations│
└─────────────────────────────────┘                           └──────────────────────────────────┘  └─────────────────┘
```

- **Authentication**: Supabase Auth continues handling login, registration, email verification, and password reset independently. Every protected endpoint validates the Supabase JWT via `get_current_user` and scopes database queries to `current_user.id`.
- **Token Security**: Authorization code exchanges happen strictly on FastAPI (`backend/`). OAuth `access_token` and `refresh_token` values are encrypted symmetrically via `EMAIL_TOKEN_ENCRYPTION_KEY` (Fernet) before storing in PostgreSQL and are never returned to frontend JavaScript.

---

## 2. Google Cloud Console Configuration

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Create or select your project (e.g., `CodeSync Workspace`).
3. Navigate to **APIs & Services → Credentials**.
4. Click **Create Credentials → OAuth client ID**.
5. Choose **Application type**: **Web application**.
6. Name it `CodeSync Email Integration`.
7. Under **Authorized redirect URIs**, add:
   - Local development: `http://127.0.0.1:8000/api/integrations/email/gmail/callback` (and/or `http://localhost:8000/api/integrations/email/gmail/callback` matching `GOOGLE_REDIRECT_URI`).
   - Production: `https://api.yourdomain.com/api/integrations/email/gmail/callback`.
8. Copy the generated **Client ID** (`GOOGLE_CLIENT_ID`) and **Client Secret** (`GOOGLE_CLIENT_SECRET`).

---

## 3. Gmail API Enablement

1. In Google Cloud Console, go to **APIs & Services → Library**.
2. Search for **Gmail API**.
3. Click **Enable**.

---

## 4. Google OAuth Consent Screen Configuration

1. Go to **APIs & Services → OAuth consent screen**.
2. Choose **External** (or **Internal** for Google Workspace organizations) and fill App Name (`CodeSync`), Support Email, and Developer Contact.
3. Click **Add or Remove Scopes** and add **only** the minimal required scopes:
   - `openid`
   - `.../auth/userinfo.email` (`email`)
   - `.../auth/userinfo.profile` (`profile`)
   - `https://www.googleapis.com/auth/gmail.send`
   - `https://www.googleapis.com/auth/gmail.readonly`
4. While in **Testing** publishing status, add your test Google accounts under **Test users**.

---

## 5. Microsoft Entra App Registration

1. Open [Microsoft Entra Admin Center](https://entra.microsoft.com/) (or Azure Portal → **App registrations**).
2. Click **New registration**:
   - Name: `CodeSync Email Integration`
   - Supported account types: **Accounts in any organizational directory and personal Microsoft accounts** (`common` tenant) — use your directory tenant ID if restricting to a single org.
   - Redirect URI (**Web**):
     - Local: `http://127.0.0.1:8000/api/integrations/email/outlook/callback`
     - Production: `https://api.yourdomain.com/api/integrations/email/outlook/callback`
3. Copy **Application (client) ID** → `MICROSOFT_CLIENT_ID`.
4. Go to **Certificates & secrets → Client secrets → New client secret**, create a secret, and copy its **Value** immediately → `MICROSOFT_CLIENT_SECRET`.

---

## 6. Microsoft Graph API Permissions

1. In the app registration, go to **API permissions → Add a permission → Microsoft Graph → Delegated permissions**.
2. Add the minimal required permissions:
   - `openid`
   - `profile`
   - `email`
   - `offline_access`
   - `User.Read`
   - `Mail.Send`
   - `Mail.Read`
3. Click **Grant admin consent** if configuring an organizational tenant.

---

## 7. Redirect URI Configuration Summary

Ensure your backend `.env` matches your registered provider URIs **character for character**:

| Provider | Local Redirect URI | Production Redirect URI |
| :--- | :--- | :--- |
| Google Gmail | `http://127.0.0.1:8000/api/integrations/email/gmail/callback` | `https://<api-domain>/api/integrations/email/gmail/callback` |
| Microsoft Outlook | `http://127.0.0.1:8000/api/integrations/email/outlook/callback` | `https://<api-domain>/api/integrations/email/outlook/callback` |

Frontend return URL after backend callback validation:
`FRONTEND_URL/settings?tab=integrations`

---

## 8. Supabase & PostgreSQL Database Migration

Run the Alembic migration to create `email_integrations` and `email_oauth_states` with unique constraints, indexes, and Row Level Security (`supabase_user_id = auth.uid()`):

```powershell
cd codesync\backend
.\venv\Scripts\python.exe -m alembic upgrade head
```

If deploying directly onto Supabase SQL Editor without Alembic RLS hooks, apply `codesync/supabase/rls_policies.sql` in **Supabase Dashboard → SQL Editor**.

---

## 9. Environment Variables

See `codesync/backend/.env.example` (never commit `.env` files to Git):

```bash
# Encryption Key (REQUIRED before connecting accounts)
# Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
EMAIL_TOKEN_ENCRYPTION_KEY=

# URLs
FRONTEND_URL=http://localhost:5173
BACKEND_URL=http://127.0.0.1:8000

# Google Gmail OAuth 2.0
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/api/integrations/email/gmail/callback

# Microsoft Outlook OAuth 2.0
MICROSOFT_CLIENT_ID=
MICROSOFT_CLIENT_SECRET=
MICROSOFT_TENANT_ID=common
MICROSOFT_REDIRECT_URI=http://127.0.0.1:8000/api/integrations/email/outlook/callback
```

---

## 10. Local Development Setup

1. Ensure PostgreSQL 17 is running and run `alembic upgrade head`.
2. Populate `codesync/.env` with `EMAIL_TOKEN_ENCRYPTION_KEY`, Google/Microsoft OAuth credentials, and Supabase settings.
3. Start FastAPI:
   ```powershell
   cd codesync\backend
   .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
4. Start Vite frontend:
   ```powershell
   cd codesync\frontend
   npm run dev
   ```
5. Sign in to CodeSync and open **Settings → Integrations → Email Accounts**.

---

## 11. Production Deployment Setup

1. Serve both Frontend (`https://app...`) and Backend API (`https://api...`) exclusively over HTTPS.
2. Update `FRONTEND_URL`, `BACKEND_URL`, `GOOGLE_REDIRECT_URI`, and `MICROSOFT_REDIRECT_URI` to HTTPS URLs matching Google Cloud & Microsoft Entra registrations.
3. Store `EMAIL_TOKEN_ENCRYPTION_KEY`, `GOOGLE_CLIENT_SECRET`, and `MICROSOFT_CLIENT_SECRET` in your host's encrypted secret manager.
4. Set `EXECUTION_MODE=production`.

---

## 12. Automated & Manual Testing Instructions

### Automated Tests
```powershell
cd codesync\backend
.\venv\Scripts\python.exe -m pytest tests/test_email_integrations.py -v

cd ..\frontend
npm test
```

### Manual Verification Checklist (Real Developer Accounts)
1. Configure real `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, and `EMAIL_TOKEN_ENCRYPTION_KEY`.
2. Sign in as User A → **Settings → Integrations → Email Accounts** → Click **Connect Gmail** → Grant consent → Verify redirect back shows `Connected`, your Gmail address, connection timestamp, scopes, and sync status.
3. Click **Connect Outlook** → Sign in to Microsoft account → Grant permissions → Verify both Gmail and Outlook cards display connected accounts simultaneously.
4. Open **Compose Email** → Send a test email with CC, subject, HTML body, and safe text attachment → Confirm delivery in the recipient mailbox and confirm `From` matches your authorized address.
5. Open **Inbox** → Search by keyword, paginate with **Next Page**, and open an HTML message → Verify script tags are stripped and attachments do not auto-download.
6. Go to **Workspace / Team Members → Invite Collaborator** → Select your connected Gmail or Outlook account in **Send Invitation Via** → Send invitation and confirm the recipient receives it from your mailbox.
7. Click **Disconnect** → Confirm dialog → Verify tokens are cleared and revoked.

---

## 13. Security Considerations

- **CSRF & PKCE**: Every connect request generates a 32-byte URL-safe state stored hashed (`SHA-256`) in `email_oauth_states` alongside an encrypted PKCE verifier, valid for 10 minutes and consumed once.
- **Zero Token Exposure**: API responses exclude `access_token_encrypted` and `refresh_token_encrypted`.
- **Sender Integrity**: `From` is locked to the authenticated connected account's verified email address.
- **Attachment & XSS Defense**: Blocked executable extensions (`.exe`, `.bat`, `.ps1`, `.sh`, `.js`, etc.), 5 MB per file / 10 MB total limit, HTML tag/event stripping in `sanitize_email_html()`, and script-disabled `<iframe sandbox="">` rendering.
- **Strict Ownership**: Every endpoint verifies `EmailIntegration.user_id == current_user.id` and returns `403` on cross-user access.

---

## 14. Troubleshooting

- **`EMAIL_TOKEN_ENCRYPTION_KEY is not configured`**: Generate a Fernet key and add it to `codesync/.env`, then restart Uvicorn.
- **`redirect_uri_mismatch` from Google/Microsoft**: Verify exact scheme (`http` vs `https`), host (`127.0.0.1` vs `localhost`), port, and `/api/integrations/email/{provider}/callback` path match both `.env` and Cloud Console/Entra.
- **Outlook personal `@outlook.com` / `@hotmail.com` sign-in error**: Confirm `MICROSOFT_TENANT_ID=common` and Entra app supports personal Microsoft accounts.
- **Gmail `invalid_grant` or `Connection expired`**: Click **Refresh Token**; if access was revoked in Google Account Security, click **Disconnect** and **Connect Gmail** again.

---

## 15. Official System Email Delivery (Gmail SMTP STARTTLS)

CodeSync uses the official Gmail sender (`CodeSync Team <codesync.workspace@gmail.com>`) over **SMTP STARTTLS (`smtp.gmail.com:587`)** inside FastAPI for workspace invitations, acceptance/rejection/cancellation notifications, and project collaboration alerts (never exposing the Gmail App Password to React).

### Required Backend `.env` Variables
```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=codesync.workspace@gmail.com
SMTP_PASSWORD=<16-character-google-app-password>
SMTP_FROM_EMAIL=codesync.workspace@gmail.com
SMTP_FROM_NAME=CodeSync Team
SMTP_USE_TLS=true
```

### How to Create the Gmail App Password
1. Sign in to `codesync.workspace@gmail.com` and enable **2-Step Verification** in Google Account Security.
2. Open **Google Account → Security → App passwords**.
3. Generate an App Password for **Mail / CodeSync**, and paste the 16-character password into `SMTP_PASSWORD` in `codesync/.env`.

### Verification & Troubleshooting
- Open **Settings → Integrations → Email Accounts** as a workspace owner/admin to view the **Official System Email (Gmail SMTP)** card (`GET /api/admin/email/status`) and run **Test SMTP & Send Email** (`POST /api/admin/email/test`).
- **`535 Authentication failed`**: Ensure 2-Step Verification is enabled and `SMTP_PASSWORD` is a valid Gmail App Password (not your regular Google account password).
- **Connection timeout on port 587**: Verify outbound TCP port `587` is allowed and `SMTP_USE_TLS=true`.

