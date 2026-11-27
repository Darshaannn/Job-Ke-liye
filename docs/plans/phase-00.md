# Phase 00 Plan — Product and Engineering Plan

## Scope
Produce the foundational planning and security architecture documents for CareerPilot without writing product code, accessing external job sites, installing software, or sending messages.

## Decisions
1. **Modular Monolith:** Python 3.14 / FastAPI + PostgreSQL 18 + React/TypeScript/Vite + one persistent worker/scheduler. No Redis, Kafka, Kubernetes, or paid APIs.
2. **Fail-Closed Security:** `DRY_RUN=true` default enforced at the final execution boundary; deny-by-default source policies; server-side approvals bound to payload/attachment hashes, expiry, and one-time nonces.
3. **Workspace Layout:** Planning artifacts placed in `docs/` at the workspace root, preserving `CareerPilot_Codex_Pack/` untouched as reference.

## Tasks
- [x] Inspect workspace and installed tool versions (Python, Node, npm, PostgreSQL, git).
- [x] Create `docs/PRODUCT.md`
- [x] Create `docs/ARCHITECTURE.md`
- [x] Create `docs/DATA_MODEL.md`
- [x] Create `docs/API_CONTRACT.md`
- [x] Create `docs/SECURITY.md`
- [x] Create `docs/SOURCE_POLICIES.md`
- [x] Create `docs/PROGRESS.md`
- [x] Create `docs/plans/phase-00.md`

## Risks & Mitigations
- **Python 3.14 wheel compatibility:** Will be verified in Phase 01 before locking `requirements.txt` / `pyproject.toml`.
- **Unverified ATS boards:** Watchlist companies will remain unmapped until explicitly verified by the user.

## Acceptance Criteria
- All 8 planning documents exist, agree with each other, and enforce fail-closed permissions.
- No product code, no outbound network calls, no software installs, no secrets printed.

## Verification
- Manual review of `docs/` files and `git status` / directory listing.
