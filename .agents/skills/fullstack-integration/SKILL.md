---
name: careerpilot-fullstack-integration
description: Verify FastAPI /api/v1 endpoints, Vite proxy, and React TypeScript build.
---
1. Run `.\.venv\Scripts\python.exe -m mypy app`.
2. Run `cd frontend; npm run build`.
3. Verify `frontend/vite.config.ts` proxies `/api` and `/health` to `http://127.0.0.1:8000`.
