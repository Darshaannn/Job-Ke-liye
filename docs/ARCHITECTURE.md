# CareerPilot — System Architecture

## 1. Architectural Style: Modular Monolith
CareerPilot is a **single-user, local-first modular monolith** running on Windows:
- **Backend:** Python 3.14 + FastAPI + SQLAlchemy 2 + Alembic + Pydantic + HTTPX.
- **Database:** PostgreSQL 18 (local instance, least-privilege role, additive migrations).
- **Frontend:** React + TypeScript + Vite (served locally, bound to loopback).
- **Worker & Scheduler:** One persistent background worker/scheduler process (no Redis, Kafka, or Celery).
- **Local LLM (Optional, Phase 05+):** Local Ollama over a dedicated internal loopback channel, only after baseline deterministic logic works.

**Why this architecture?** A modular monolith avoids distributed-systems overhead (message brokers, container orchestration) while keeping clear module boundaries (`discovery`, `matching`, `preparation`, `outreach`, `execution`, `audit`) and strict dependency direction.

## 2. End-to-End Sequence
```
[Discovery (Read-Only)]
   │  (ATS GET / Manual Import)
   ▼
[Deduplication & Normalization]
   │  (jobs + job_occurrences)
   ▼
[Deterministic Matching & Ranking]
   │  (eligibility rules + explainable score)
   ▼
[Human Review & Preparation]
   │  (resume/answer bank + optional local LLM draft)
   ▼
[Immutable Action Package + Server-Side Approval]
   │  (canonical payload hash, attachment hash, nonce, expiry)
   ▼
[Final Execution Boundary (DRY_RUN=true by default)]
   ├──► Manual Handoff (LinkedIn/Wellfound/Indeed) ──► User Confirms
   └──► Permitted Adapter / Gmail / Demo Adapter ───► Attempt + Confirmation
   ▼
[Outreach & Tracking]
   │  (separate authorization, 1 contact/company, max 1 follow-up)
   ▼
[SSE Event Stream & Audit Log]
```

## 3. Process Roles & Durable Queue
- **API Process:** Handles HTTP `/api/v1` requests, Origin/Host/CSRF validation, server-side approval minting, and SSE streaming (with persisted event IDs for reconnection).
- **Persistent Worker & Scheduler:** Polls the PostgreSQL `tasks` table using row-level locking (`FOR UPDATE SKIP LOCKED`) with lease timestamps (`lease_expires_at`) for crash recovery.
  - **Retries:** Allowed *only* for idempotent read-only tasks (e.g., ATS board GET).
  - **No Automatic Retries:** External write attempts (`action_attempts`) are immutable; an ambiguous network/API result is recorded as `UNCONFIRMED` and requires human review.
- **Catch-up on Restart:** When the PC sleeps or shuts down, the scheduler pauses and catches up missed read-only discovery windows on restart.

## 4. Trust Boundaries & Dependency Direction
- **Loopback Binding:** API and Vite dev/preview servers bind strictly to `127.0.0.1` / `localhost`. No wildcard CORS.
- **Untrusted Input Boundary:** Job descriptions, web pages, and emails are treated strictly as *data*, never as commands. AI outputs are structured JSON validated by Pydantic; deterministic policy code authorizes all actions.
- **Outbound Network Boundary:** Fixed adapter endpoints, HTTPS only, exact origin/path checks, bounded size/time, no redirects by default, no cookies, no ambient proxy/env credentials. Local DB/Ollama/OAuth loopback channels are isolated and never reachable via user-supplied URLs.
