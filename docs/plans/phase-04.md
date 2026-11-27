# Phase 04 Plan — React Command Centre & Real-Time Activity

## Scope
Build the React + TypeScript + Vite command centre backed by the real FastAPI API, with persisted SSE events (`/api/v1/events` + `Last-Event-ID` replay), dashboard summary counts, discovery pause vs. outbound kill switch controls, and disabled-with-explanation placeholders for future phases.

## Decisions
1. **Same-Origin Dev Proxy:** Vite proxies `/api` and `/health` to `http://127.0.0.1:8000` so `HttpOnly` session cookies and CSRF headers work without wildcard CORS.
2. **Persisted SSE Events:** `events` table with monotonic `id`, `event_type`, `summary` (sanitized, no PII), and `created_at`. `GET /api/v1/events` replays missed events when `Last-Event-ID` is provided.
3. **Neutral Slate/White UI:** Accessible keyboard focus, clear loading/empty/error states, and explicit separation between Discovery Pause and Outbound Kill Switch.

## Tasks
- [ ] Add `PersistedEvent` model (`app/models/events.py`) and `/api/v1/events` + `/api/v1/dashboard/summary` endpoints.
- [ ] Add `tests/test_dashboard.py` and run `pytest` + `mypy`.
- [ ] Scaffold `frontend/` (React + TypeScript + Vite) and run `npm install` + `npm run build`.
- [ ] Update `docs/PROGRESS.md` and stop for review.
