# CareerPilot — End-to-End Verification

- **Backend Unit & Integration Suite:** `.\.venv\Scripts\python.exe -m pytest -v` → **74/74 PASS** (in-memory SQLite + mocked transports).
- **Type Checking:** `.\.venv\Scripts\python.exe -m mypy app` → **PASS (0 issues)**.
- **Frontend Build:** `cd frontend; npm run build` → **PASS (`tsc -b && vite build`)**.
- **Live Groq Smoke Test:** 10/10 calls (`openai/gpt-oss-120b` & `openai/gpt-oss-20b`) returned `HTTP 200` and non-empty content with `max_completion_tokens=1024`, `reasoning_effort="low"`.
- **PostgreSQL 18 Live Migration:** `NOT RUN` (awaiting local `careerpilot_dev` credentials in `.env`).
