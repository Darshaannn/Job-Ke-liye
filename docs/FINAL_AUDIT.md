# CareerPilot — Final Independent Audit

## 1. Executive Summary
CareerPilot's local-first modular monolith (FastAPI + SQLAlchemy 2 + Alembic + React/TypeScript/Vite) has a **strong security foundation** (loopback binding, `HttpOnly` + `SameSite=Strict` + `X-CSRF-Token`, Fernet encryption with OS keyring fail-closed, `DRY_RUN=true`, outbound kill switch, hash-bound approvals, and idempotency keys).

However, **it is NOT yet ready for real-data / live production use** due to:
1. **Phase 02 (`02-discovery.md`) was skipped:** There is no persistent worker/scheduler, no ATS board fetcher (`Greenhouse`/`Lever`/`Ashby`), and no manual job import endpoint.
2. **Live PostgreSQL 18 migrations (`alembic upgrade head`) have NOT been run:** All 16 `pytest` tests run against in-memory SQLite.
3. **Optional integrations are offline/mock-only:** Local Ollama LLM drafting, `pypdf` resume parsing, `sentence-transformers` embeddings, and live Gmail OAuth PKCE transport are not wired to live endpoints.

## 2. Cost Verification
- **Runtime API/Hosting Cost:** **\$0**.
- **Dependencies:** FastAPI, Uvicorn, SQLAlchemy, Alembic, `psycopg`, Pydantic, `cryptography`, `keyring`, `httpx`, `scikit-learn`, `pytest`, `mypy`, `ruff`, React, Vite, PostgreSQL 18 (all free/open-source, local-only).
- **Free-Service Limitations:** Local PC sleep/off pauses any future scheduler; Gmail OAuth in Google Cloud test mode has 7-day refresh token expiry unless published.
