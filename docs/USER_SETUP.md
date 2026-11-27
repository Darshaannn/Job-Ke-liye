# CareerPilot — User Setup Guide (Windows PowerShell)

## 1. Prerequisites
- Python 3.14.7 (`.venv` already created with dependencies)
- Node.js v24.22.0 / npm 11.19.1 (`frontend/node_modules` already installed)
- PostgreSQL 18.6 (`postgresql-x64-18` service running)

## 2. Database & Environment Setup
```powershell
copy .env.example .env
# Edit .env with your local PostgreSQL 18 credentials for careerpilot_dev
.\.venv\Scripts\python.exe -m alembic upgrade head
```

## 3. Run Locally
```powershell
# Terminal 1: Backend (127.0.0.1:8000)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2: Frontend (127.0.0.1:5173)
cd frontend; npm run dev
```

## 4. Run Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m mypy app
cd frontend; npm run build
```
