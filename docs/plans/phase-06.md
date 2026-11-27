# Phase 06 Plan — Company Research & Professional Outreach Drafts

## Scope
Build an evidence-based company registry, verified hiring contact management, and selective outreach draft generation (manual LinkedIn note & email draft) with opt-out, duplicate suppression, and speculative vs. post-application separation.

## Decisions
1. **No Guessed Domains:** Companies start `unverified` until the user supplies/approves the official domain and evidence.
2. **Verification != Domain Match:** An email matching a company domain is not sufficient proof; `is_verified_hiring_contact` must be explicitly verified from an official hiring/careers source.
3. **Selective Outreach Policy:** Default max 1 active contact per company, max 1 follow-up, immediate opt-out enforcement, and explicit `speculative` labeling when no application exists.

## Tasks
- [ ] Add `Company`, `Contact`, and `OutreachDraft` models (`app/models/outreach.py`) and migration `0004_company_outreach.py`.
- [ ] Implement `app/schemas/outreach.py` and `app/services/outreach_service.py`.
- [ ] Add `/api/v1/companies`, `/api/v1/contacts`, and `/api/v1/outreach/drafts` endpoints in `app/api/routes.py`.
- [ ] Add `tests/test_outreach.py` (unverified recipient block, opt-out block, duplicate contact suppression, speculative labeling).
- [ ] Run `pytest`, `mypy`, and update `docs/PROGRESS.md`.
