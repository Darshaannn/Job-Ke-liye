# Phase 08 Plan — Application Workflow & Authorized Execution

## Scope
Implement the application execution boundary with a strict source capability matrix (`MANUAL`, `PERMITTED_WRITE`, `DISABLED`), manual handoff confirmation, synthetic demo submission adapter, and one-time approval consumption.

## Decisions
1. **Real Submissions Disabled by Default:** LinkedIn/Wellfound/Indeed/unknown sources are `MANUAL` or `DISABLED`; only `synthetic_demo` is `PERMITTED_WRITE` in dev/test.
2. **One-Time Approval & Idempotency:** Executing an application consumes the `Approval` (`revoked=True`) and claims a unique `idempotency_key` in `application_attempts`.
3. **Ambiguous Side Effects:** Timeouts or 200-without-proof record `unconfirmed` and never auto-retry.

## Tasks
- [ ] Add `ApplicationAttempt` model (`app/models/application.py`) and migration `0006_application_attempts.py`.
- [ ] Implement `app/services/application_service.py` and `POST /api/v1/applications/execute` in `app/api/routes.py`.
- [ ] Add `tests/test_application.py` and run `pytest` + `mypy`.
- [ ] Update `docs/PROGRESS.md` and stop for review.
