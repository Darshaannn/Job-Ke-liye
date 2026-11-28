---
name: careerpilot-runtime-debugging
description: Executable procedure to diagnose backend 500/503 errors, PostgreSQL connectivity, and Alembic migrations.
---
1. Check `.\.venv\Scripts\python.exe -m alembic current`.
2. Verify `/health/live` and `/health/ready` on `http://127.0.0.1:8000`.
3. Inspect `.env` `DATABASE_URL` (never print secrets) and run `.\.venv\Scripts\python.exe -m alembic upgrade head`.
4. Run `.\.venv\Scripts\python.exe -m pytest -v`.
