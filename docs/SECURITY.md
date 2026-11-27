# CareerPilot — Security Architecture & Threat Model

## 1. Core Security Invariants
- **Default `DRY_RUN=true`:** Enforced at the final execution boundary, not merely in the UI.
- **No Real PII Until Security Gate:** Synthetic data and mocked network only during early development; real resume/credentials/contacts are imported locally only after encryption, loopback binding, and redaction are verified.
- **No Arbitrary Browsing or Shell by AI:** Untrusted job descriptions, webpages, and emails are strictly *data*, never commands.

## 2. Threat Model & Controls
| Threat | Control | Test Scenario |
|---|---|---|
| **Malicious Job Text / Prompt Injection** | Treat external text as untrusted data; AI outputs structured JSON validated by Pydantic; deterministic policy authorizes actions. | Inject instruction-like text in mock job description; verify no unauthorized tool/URL/action is triggered. |
| **SSRF / Redirects / DNS Rebinding** | Fixed adapter endpoints, HTTPS only, exact origin/path checks, no redirects by default, reject userinfo/private/loopback IPs; bind actual connection to vetted address with TLS host validation. | Attempt fetch to `http://127.0.0.1`, `169.254.169.254`, or redirect to internal IP; verify rejection. |
| **Cross-Origin Localhost Requests (CSRF)** | Bind to `127.0.0.1`, no wildcard CORS, validate `Origin`/`Host`, `HttpOnly` + `SameSite=Strict` session cookie + `X-CSRF-Token`. | Send `POST` with foreign `Origin` or missing CSRF token; verify `403`. |
| **Duplicate / Mutated Submissions** | Server-side approval bound to action, recipient, canonical payload hash, attachment hash, candidate revision, policy version, expiry, and one-time nonce; immutable `action_attempts` with `idempotency_key`. | Mutate payload after approval or replay nonce; verify execution is blocked. |
| **Stolen Secrets / PII Exposure** | Authenticated encryption at rest with OS-backed keys (fail closed if unavailable); redact logs, errors, audit payloads, and SSE events; no PII in URLs or `localStorage`. | Inspect logs and API error responses with synthetic PII; verify redaction. |
| **Scam / Unverified Employers** | Deny-by-default source policy; flag unknown stipends; no automatic acceptance of offers, assessments, or payments. | Import job with unknown stipend/unapproved source; verify flagged/blocked. |

## 3. Residual Risks
- Local machine compromise (malware/keylogger on the user's Windows PC) is outside the application's threat boundary.
- External ATS/email providers could change their public APIs or terms; source policies must be re-verified before enabling live reads/writes.
