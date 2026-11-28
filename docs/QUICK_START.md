# CareerPilot — Quick Start (Windows PowerShell)

1. **Configure `.env`:**
   - Set `DATABASE_URL=postgresql+psycopg://<user>:<password>@127.0.0.1:5432/careerpilot_dev`
   - Keep `DRY_RUN=true` and `OUTBOUND_KILL_SWITCH=true`.
   - `GROQ_API_KEY` is optional (configured in `.env`, never committed).

2. **Run Database Migrations:**
   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```

3. **Start Backend & Frontend:**
   ```powershell
   # Terminal 1
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   # Terminal 2
   cd frontend; npm run dev
   ```

4. **Open:** `http://127.0.0.1:5173`
