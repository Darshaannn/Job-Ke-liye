# CareerPilot — Release Blockers

1. **[RESOLVED — PARTIAL]** Phase 02 (`02-discovery.md`) core models (`Source`, `JobOccurrence`, `Task`), manual job import (`POST /api/v1/jobs/import`), canonical deduplication, and durable task lease recovery are now implemented and tested (`tests/test_discovery.py`). Live ATS `GET` polling remains disabled until PostgreSQL is configured.
2. **[HIGH — REMAINING BLOCKER]** Live PostgreSQL 18 Migrations Not Executed: `careerpilot_dev` and `careerpilot_test` databases and least-privilege `careerpilot_app` role are not yet provisioned; `alembic upgrade head` is `NOT RUN`.
3. **[MEDIUM]** Missing `pypdf` Upload & Live Ollama / Gmail OAuth PKCE: Currently offline/mock-only; must be implemented and tested before real-data use.
4. **[LOW]** `ruff` Line-Length Warnings: 11 `E501` (>100 chars) warnings remain.
