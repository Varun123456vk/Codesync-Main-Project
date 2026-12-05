# CodeSync Local Agent

Lightweight, cross-platform (Windows, macOS, Linux) local runtime bridge for **CodeSync Local Execution Mode**.

## Security Model
- Binds strictly to `127.0.0.1:47821`
- Rejects unauthenticated requests (`401`) and unauthorized origins (`403`)
- Requires explicit one-time pairing code exchange (`POST /pair`) for a short-lived Bearer token
- Enforces workspace directory containment and an explicit allowlist of compiler/runtime commands

## Quick Start
```bash
python agent.py --port 47821
```
Copy the printed **One-Time Pairing Code** into CodeSync IDE → **Execution Mode: Local** → **Pair Local Agent**.
