# CareerPilot — Progress & Phase Checklist

## Environment & Prerequisites
- **OS:** Windows (PowerShell primary)
- **Python:** 3.14.7
- **Node.js / npm:** v24.22.0 / 11.19.1
- **PostgreSQL:** 18.6 (`psql`)
- **Git:** 2.53.0.windows.1
- **Budget:** \$0 runtime API/hosting spend.
- **Hardware:** Local PC; scheduler pauses on sleep/shutdown and catches up on restart.

## Phase Checklist
| Phase | Title | Status | Acceptance Criteria Summary |
|---|---|---|---|
| **00** | Product & Engineering Plan | **DONE** | Planning docs (`PRODUCT`, `ARCHITECTURE`, `DATA_MODEL`, `API_CONTRACT`, `SECURITY`, `SOURCE_POLICIES`, `PROGRESS`, `plans/phase-00.md`) complete, consistent, fail-closed; no product code. |
| **01** | Foundation | **IN PROGRESS (Review)** | FastAPI + SQLAlchemy 2 + Alembic + encrypted local profile/preferences + `DRY_RUN=true` + CSRF/Origin guards + 6/6 pytest + mypy pass. Live PostgreSQL `careerpilot_dev`/`careerpilot_test` migration `NOT RUN` (awaiting DB role/credentials). |
| **02** | Discovery | **PARTIAL (Remediation)** | `Source`, `JobOccurrence`, `Task` models + migration `0007`, `POST /api/v1/jobs/import`, canonical deduplication, durable task lease recovery (`tests/test_discovery.py`). Live ATS polling pending DB setup. |
| **03** | Matching | **IN PROGRESS (Review)** | Deterministic eligibility gates, skill taxonomy, TF-IDF ranker (`scikit-learn`), `Job`/`Match` models + migration `0002`, `/api/v1/jobs/{id}/match` & `/api/v1/matches`, 10/10 pytest + mypy pass. Note: Phase 02 (`discovery`) still Pending. |
| **04** | Dashboard | **IN PROGRESS (Review)** | React/TypeScript/Vite command centre (`frontend/`), `/api/v1/dashboard/summary` & `/api/v1/events` SSE with `Last-Event-ID` replay, discovery pause vs. kill switch UI, 11/11 pytest + mypy + `npm run build` pass. |
| **05** | Preparation | **IN PROGRESS (Review)** | `ResumeVersion`, `AnswerBankEntry`, `ActionPackage`, `Approval` models + migration `0003`, offline deterministic drafting, PII non-leakage, SHA-256 hash-bound approvals, 12/12 pytest + mypy pass. |
| **06** | Research & Outreach | **IN PROGRESS (Review)** | `Company`, `Contact`, `OutreachDraft` models + migration `0004`, verified-recipient & opt-out enforcement, speculative labeling, 13/13 pytest + mypy pass. |
| **07** | Email (Gmail) | **IN PROGRESS (Review)** | `OAuthConnection` & `EmailAttempt` models + migration `0005`, kill-switch/dry-run/idempotency gates, ambiguous timeout `unconfirmed` handling, inbound mail parser, 14/14 pytest + mypy pass. |
| **08** | Application Execution | **IN PROGRESS (Review)** | `ApplicationAttempt` model + migration `0006`, source capability matrix (`MANUAL`/`READ_ONLY`/`PERMITTED_WRITE`/`DISABLED`), one-time nonce consumption, manual handoff & synthetic demo adapter, 15/15 pytest + mypy pass. |
| **09** | Analytics & Scheduling | **IN PROGRESS (Review)** | SQL-backed analytics summary (explicit denominators, zero-denominator safe, skill-gap frequency), formula-escaped CSV export, 16/16 pytest + mypy pass. |
| **10** | Release & Security QA | **IN PROGRESS (Review)** | `RELEASE_CHECKLIST.md`, `TEST_REPORT.md`, `OPERATIONS.md`, `README.md` created; 16/16 pytest + mypy + frontend build pass. Live PostgreSQL migration `NOT RUN` (awaiting DB credentials). |

## Unresolved Constraints
1. Python 3.14.7 is very recent; package wheel availability (e.g., `psycopg`, `pydantic-core`, `cryptography`) must be verified when creating the virtual environment in Phase 01.
2. PostgreSQL 18.6 local service status, port, and least-privilege role setup have not been inspected/configured yet (no installs/DB changes in Phase 00).
3. Watchlist company identities (Rivexta, Auroscale, Digital Dictionary, Better, The Paddock) and their ATS board identifiers are unverified.
