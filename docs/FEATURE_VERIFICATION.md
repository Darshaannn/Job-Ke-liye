# CareerPilot — Feature Verification Matrix

| Feature | Status | Evidence |
|---|---|---|
| **Candidate Profile & Knowledge Base** | **PASS** | `app/services/profile_service.py`, `tests/test_foundation.py` (encrypted CRUD, revision bump, export/delete). |
| **Job Source Selection & Discovery** | **NOT TESTED / MISSING** | Phase 02 (`02-discovery.md`) was not implemented; `app/worker/__init__.py` is empty. |
| **Real Job Retrieval** | **NOT TESTED / MISSING** | No ATS `GET` adapter (Greenhouse/Lever/Ashby) implemented yet. |
| **Job Normalization & Deduplication** | **PARTIAL** | `jobs.canonical_hash` unique constraint exists in `app/models/matching.py`, but no ingestion pipeline populates it. |
| **Eligibility Filtering & Matching** | **PASS** | `app/services/matching_service.py`, `tests/test_matching.py` (hard gates, `java` != `javascript`, TF-IDF, 20-item corpus). |
| **Real-Time Frontend Updates (SSE)** | **PASS** | `GET /api/v1/events` with `Last-Event-ID` replay, `tests/test_dashboard.py`, `frontend/` builds cleanly. |
| **Individual & Bulk Approvals** | **PARTIAL** | Single-package hash-bound approval (`POST /api/v1/packages/{id}/approve`) passes; bulk approval UI/API not implemented. |
| **Resume Parsing & Application Prep** | **PARTIAL** | Offline deterministic drafting & hash-bound packages pass (`tests/test_preparation.py`); `pypdf` upload endpoint not implemented. |
| **Local LLM Integration (Ollama)** | **NOT TESTED / MISSING** | Deterministic template fallback works; live Ollama loopback client not implemented. |
| **Company Research & Hiring Contacts** | **PASS** | `app/services/outreach_service.py`, `tests/test_outreach.py` (verified-contact & opt-out enforcement). |
| **LinkedIn Outreach Preparation** | **PASS** | Manual-only `linkedin_manual` draft generation (no automation). |
| **Gmail Integration** | **PARTIAL (Mock-Only)** | `FakeEmailTransport`, `DRY_RUN`, kill switch, idempotency, `unconfirmed` timeout, and inbound classifier pass (`tests/test_email.py`); live OAuth PKCE flow not wired. |
| **Application Execution & Confirmation** | **PASS (Synthetic)** | `app/services/application_service.py`, `tests/test_application.py` (manual handoff + `synthetic_demo` receipt). |
| **Scheduling, Analytics & Follow-Ups** | **PARTIAL** | SQL analytics & CSV escaping pass (`tests/test_analytics.py`); background scheduler not implemented. |
