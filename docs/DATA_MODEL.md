# CareerPilot — Data Model

## 1. Conventions
- **Timestamps:** All timestamps are UTC (`TIMESTAMPTZ`).
- **Money:** Stored as `amount_min`, `amount_max` (nullable integers), `currency` (e.g., `INR`), `period` (`monthly`, `yearly`, `hourly`, `unknown`). Unknown stipends are `NULL` + `stipend_status = 'unknown'`.
- **Single-User Owner:** Sensitive tables include `owner_id` (local single-user identifier) to enforce data isolation.
- **Encryption:** Sensitive PII fields and attachments are encrypted at rest using authenticated encryption with OS-backed keys.

## 2. Core Entities & Relationships (ERD Summary)
- `profiles` (1) ──< `profile_facts` (N) [verified / inferred / unknown]
- `profiles` (1) ──< `resume_versions` (N)
- `profiles` (1) ──< `answer_bank` (N)
- `profiles` (1) ──< `preferences` (1)
- `sources` (1) ──< `company_board_mappings` (N) ──< `job_occurrences` (N) >── (1) `jobs`
- `jobs` (1) ──< `matches` (N)
- `matches` (1) ──< `applications` (N) ──< `action_packages` (N) ──< `approvals` (N)
- `companies` (1) ──< `contacts` (N) ──< `outreach_messages` (N)
- `tasks` (durable queue) | `action_attempts` (immutable) | `events` (SSE persisted) | `audit_logs` (redacted)

## 3. Key Constraints & Unique Keys
- `sources`: `UNIQUE (name)`
- `company_board_mappings`: `UNIQUE (source_id, board_identifier)`
- `jobs`: `UNIQUE (canonical_hash)` (normalized company + title + location/url key)
- `job_occurrences`: `UNIQUE (source_id, external_job_id)`
- `matches`: `UNIQUE (owner_id, job_id)`
- `approvals`: `UNIQUE (nonce)` (one-time use)
- `action_attempts`: `UNIQUE (idempotency_key)`

## 4. Status Machines & Invalid Transitions
- **Application Status:**
  `discovered` → `shortlisted` → `preparing` → `ready_for_approval` → `approved` → `handed_off` / `submitted_dry_run` / `submitted_live` → `confirmed` | `unconfirmed` | `rejected` | `withdrawn`
  - *Invalid:* Jumping from `discovered` directly to `submitted_live`; mutating an `approved` package without invalidating the approval.
- **Action Attempt Status:**
  `pending` → `dry_run_ok` | `confirmed` | `unconfirmed` | `blocked` | `failed`
  - *Invalid:* Retrying an `unconfirmed` external write automatically.

## 5. Retention
- Raw external job payloads are retained for a bounded window (e.g., 30 days) and purged by the worker; redacted audit logs and user-confirmed application records are retained until user-triggered local export/delete.
