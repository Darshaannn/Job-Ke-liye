# CareerPilot — Local Operations Runbook (Windows PowerShell)

## 1. Setup
```powershell
copy .env.example .env
# Edit .env with local PostgreSQL 18 credentials for careerpilot_dev
.\.venv\Scripts\python.exe -m alembic upgrade head
```

## 2. Start Backend & Frontend
```powershell
# Terminal 1 (Backend, loopback-only)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend, loopback-only)
cd frontend; npm run dev
```

## 3. Emergency Stop & Safety Controls
- **Outbound Kill Switch:** `POST /api/v1/controls/kill-switch` with `{"enabled": true}` (or toggle in Settings UI). Blocks all external writes immediately.
- **Discovery Pause:** `POST /api/v1/controls/discovery` with `{"enabled": false}`.
- **OAuth Revoke:** `POST /api/v1/oauth/gmail/revoke`.
- **Local Data Export / Delete:** `GET /api/v1/export` and `DELETE /api/v1/delete`.
