# Phase 05 Plan — Application Preparation, Resume Versions, Answer Bank & Local AI

## Scope
Build truthful, reviewable application packages with immutable snapshots, resume versions, answer bank, deterministic offline template drafting (with optional local Ollama interface), and server-side hash-bound preparation approvals.

## Decisions
1. **Offline-First Drafting:** Deterministic template generator works 100% offline without Ollama; optional Ollama interface is loopback-only and strictly structured via Pydantic.
2. **PII & Prompt Grounding:** Model/template context receives only verified `ProfileFact` IDs and sanitized job text—never phone, email, or secrets.
3. **Immutable Action Packages:** Canonical SHA-256 `payload_hash` and `attachment_hash`. Any edit creates a new revision and invalidates prior approvals.

## Tasks
- [ ] Add `ResumeVersion`, `AnswerBankEntry`, `ActionPackage`, and `Approval` models + migration `0003_preparation_packages.py`.
- [ ] Implement `app/schemas/preparation.py` and `app/services/preparation_service.py`.
- [ ] Add `/api/v1/packages` and `/api/v1/packages/{id}/approve` endpoints in `app/api/routes.py`.
- [ ] Add `tests/test_preparation.py` (hallucination/PII-leakage/hash-invalidation/offline-draft tests).
- [ ] Run `pytest`, `mypy`, and update `docs/PROGRESS.md`.
