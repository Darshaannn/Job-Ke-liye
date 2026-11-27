# CareerPilot — Release Checklist (Local V1)

- [x] **Loopback-only binding:** `127.0.0.1` for API (`uvicorn`) and frontend (`vite`).
- [x] **Fail-closed defaults:** `DRY_RUN=true`, `OUTBOUND_KILL_SWITCH=true`, `SYNTHETIC_ONLY=true`.
- [x] **Local Auth & CSRF:** `HttpOnly`, `SameSite=Strict` session cookie + `X-CSRF-Token` + `Host`/`Origin` validation.
- [x] **Encrypted PII at Rest:** `EncryptionService` (Fernet) + OS keyring; fails closed if key missing.
- [x] **No Real PII in Repo/Logs:** `.env` gitignored; `RedactingFilter` active on root logger.
- [x] **Offline Test Suite:** `pytest -v` (16/16), `mypy app` (0 issues), `frontend` (`npm run build`).
- [ ] **Live PostgreSQL 18 Migration:** `NOT RUN` (awaiting local `careerpilot_dev`/`careerpilot_test` DB role & credentials).
- [ ] **Phase 02 (Discovery Worker):** `Pending` (skipped in sequence; minimal `Job` model used for matching/preparation).
