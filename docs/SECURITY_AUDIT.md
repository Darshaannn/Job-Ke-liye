# CareerPilot — Security Audit

## 1. Verified Controls (PASS)
- **Loopback-Only Binding & Origin/Host/CSRF:** `app/core/security.py` rejects untrusted `Origin`/`Host` and missing `X-CSRF-Token` (`403`/`401`), verified in `tests/test_foundation.py`.
- **Encrypted PII at Rest:** `app/core/encryption.py` uses Fernet authenticated encryption with OS keyring; fails closed (`SecureStorageUnavailableError`) when key is missing.
- **No PII in Logs / Drafts:** `RedactingFilter` in `app/core/logging.py`; `tests/test_preparation.py` verifies canary email/phone do not leak into drafts.
- **Final-Boundary Kill Switch & Dry-Run:** Enforced in `email_service.py` and `application_service.py` (not just UI).
- **Hash-Bound Approvals & Idempotency:** `ActionPackage` SHA-256 hashes + one-time `nonce` + unique `idempotency_key` prevent replay and post-approval mutation.

## 2. Security Gaps / Risks
- **[MEDIUM] Live PostgreSQL Role & TLS/Localhost Setup Unverified:** `alembic upgrade head` has not been run against PostgreSQL 18.
- **[LOW] In-Memory Session Store:** `_ACTIVE_SESSIONS` in `app/core/security.py` is in-memory and resets on server restart.
