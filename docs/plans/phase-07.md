# Phase 07 Plan — Gmail Integration, Replies & Outreach Authorization

## Scope
Build the official OAuth/email execution boundary with `DRY_RUN=true` default, outbound kill switch, durable `EmailAttempt` with unique `idempotency_key`, ambiguous-result `unconfirmed` handling (no blind retry), and deterministic inbound email classification.

## Decisions
1. **Final-Boundary Enforcement:** `outbound_kill_switch` and `dry_run` are checked inside `send_outreach_email` right before transport dispatch.
2. **Idempotency & Ambiguous Results:** Every send claims a unique `idempotency_key` in `email_attempts`. On transport timeout/error, status is recorded as `unconfirmed` and never retried automatically.
3. **Manual Fallback & OAuth Revoke:** Supports manual EML/text parsing without OAuth, and `POST /api/v1/oauth/gmail/revoke` to disconnect cleanly.

## Tasks
- [ ] Add `EmailAttempt` and `OAuthConnection` models (`app/models/email.py`) and migration `0005_email_attempts.py`.
- [ ] Implement `app/services/email_service.py` (transport interface, `send_outreach_email`, `classify_inbound_email`, `revoke_oauth`).
- [ ] Add `/api/v1/email/send`, `/api/v1/email/parse`, and `/api/v1/oauth/gmail/revoke` in `app/api/routes.py`.
- [ ] Add `tests/test_email.py` and run `pytest` + `mypy`.
- [ ] Update `docs/PROGRESS.md` and stop for review.
