# Phase 01 Plan — Foundation, Database, Profile & Security Baseline

## Scope
Build the local-first FastAPI backend, PostgreSQL 18 schema (via Alembic), encrypted local profile/preferences/facts CRUD with synthetic seed data, local session + CSRF + Origin/Host security baseline, and `DRY_RUN=true` / kill-switch persistent controls.

## Decisions
1. **Python 3.14.7 + `.venv`:** Use a local `.venv` with pinned dependencies in `pyproject.toml`.
2. **PostgreSQL 18:** Use `careerpilot_dev` and `careerpilot_test` databases with a least-privilege role (`careerpilot_app`). If DB credentials are not yet configured, document exact setup commands and run SQLite/in-memory or skip DB-dependent tests honestly as `BLOCKED`/`NOT RUN`.
3. **Security Baseline:**
   - Loopback-only binding (`127.0.0.1`), exact `Host` and `Origin` validation, no wildcard CORS.
   - Local session cookie (`HttpOnly`, `SameSite=Strict`) + `X-CSRF-Token` header on mutations.
   - Authenticated encryption (Fernet/AES-GCM via `cryptography`) with OS keyring (`keyring`); fail closed into synthetic-only mode if secure storage is unavailable.
   - Redacted logging and audit events (no PII/secrets in logs, errors, or DB audit payloads).

## Tasks
- [x] Create `.gitignore`, `.env.example`, `pyproject.toml`, and `docs/plans/phase-01.md`.
- [x] Create `.venv` and install pinned dependencies; verify Python 3.14.7 compatibility.
- [x] Implement `app/core` (config, security, encryption, logging, session/CSRF).
- [x] Implement `app/db` (engine, session, base) and `app/models` (profile, facts, preferences, system_settings, audit_events).
- [x] Initialize Alembic and create initial migration.
- [x] Implement `app/schemas`, `app/services`, and `app/api` (`/health/live`, `/health/ready`, `/api/v1/auth/session`, `/api/v1/profile`, `/api/v1/preferences`, `/api/v1/facts`, `/api/v1/controls/*`, `/api/v1/export`, `/api/v1/delete`).
- [x] Write and run `pytest`, `ruff`, and `mypy`.
- [x] Update `docs/PROGRESS.md` and stop for review.

## Acceptance Criteria
- `/health/live` and `/health/ready` work; Alembic migration runs cleanly on a fresh disposable DB.
- Profile, preferences, and facts CRUD work with validation (enums, money, location, explicit unknowns) and revision tracking.
- Sensitive values are encrypted at rest and not found in plaintext in DB or logs; missing key fails closed.
- Untrusted `Origin`/`Host` and missing CSRF/session are rejected (`403`/`401`).
- `.env` is gitignored; export/delete and transaction rollback tests pass.
