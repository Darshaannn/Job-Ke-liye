# CareerPilot — Implementation Checklist

| Area | Status | Evidence / Notes |
|---|---|---|
| **Local Auth, CSRF, Origin/Host, Encrypted PII** | **PASS** | `app/core/security.py`, `app/core/encryption.py`, `tests/test_foundation.py` |
| **Onboarding Wizard & Resume Parser (PDF/DOCX)** | **PASS** | `frontend/src/OnboardingWizard.tsx`, `app/services/resume_parser.py`, `tests/test_onboarding.py`, `tests/test_resume_and_answer_bank.py` |
| **Discovery Engine (Manual + Greenhouse/Lever/Ashby)** | **PASS (Mocked/Offline)** | `app/services/discovery_service.py`, `tests/test_discovery.py` |
| **Eligibility & TF-IDF Matching** | **PASS** | `app/services/matching_service.py`, `tests/test_matching.py` |
| **Dark-First SaaS Frontend & SSE** | **PASS** | `frontend/src/App.tsx`, `tests/test_dashboard.py`, `npm run build` |
| **Groq AI Provider & 50-Case Eval** | **PASS (Smoke + Offline)** | `app/services/ai_provider.py`, `docs/AI_EVALUATION_REPORT.md`, `tests/test_ai_evaluation.py` |
| **Company Research & Outreach Drafts** | **PASS** | `app/services/outreach_service.py`, `tests/test_outreach.py` |
| **Email & Application Execution Boundary** | **PASS (Dry-Run/Demo)** | `app/services/email_service.py`, `app/services/application_service.py` |
| **PostgreSQL 18 Live Migrations** | **BLOCKED** | Awaiting local `careerpilot_dev` / `careerpilot_app` DB credentials in `.env` |
| **Live Gmail OAuth** | **BLOCKED** | Awaiting user-provided Google OAuth desktop credentials |
