# CareerPilot — Test Report

| Suite / Tool | Command | Result | Scope & Notes |
|---|---|---|---|
| **Backend Unit & Integration** | `.\.venv\Scripts\python.exe -m pytest -v` | **PASS (16/16)** | In-memory SQLite + `FakeKeyring` + `FakeEmailTransport`. Covers foundation, matching, dashboard/SSE, preparation, outreach, email, application, and analytics. |
| **Type Checking** | `.\.venv\Scripts\python.exe -m mypy app` | **PASS** | 33 source files checked, 0 errors. |
| **Frontend Build** | `cd frontend; npm run build` | **PASS** | `tsc -b && vite build` succeeded (29 modules). |
| **PostgreSQL Alembic** | `alembic upgrade head` | **NOT RUN** | `postgresql-x64-18` is running, but `careerpilot_dev`/`careerpilot_test` DBs and `careerpilot_app` role are not yet configured. |
| **Live External Integrations** | N/A | **DISABLED** | `DRY_RUN=true`, `OUTBOUND_KILL_SWITCH=true`; no live employer or Gmail calls made. |
