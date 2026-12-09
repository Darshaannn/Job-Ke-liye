# CareerPilot — Master Roadmap & Checkpoint 00 Baseline

**Baseline Git Revision:** `b6f037e` (`main`)  
**Alembic Revision:** `c6d7e8f0a1b2 (head)` (`PostgresqlImpl`)  
**Database Backup:** `backups/cp00_final_backup.sql` (16,727,566 bytes, untracked in `.gitignore`)  
**Runtime Status:** Backend (`http://127.0.0.1:8000`) and Frontend (`http://127.0.0.1:5173`) running; `/api/v1/auth/session` returns `200 OK`; `DRY_RUN=true`, `OUTBOUND_KILL_SWITCH=true`.

---

## Master Checkpoints (CP00–CP08)

| Checkpoint | Scope | Status |
| --- | --- | --- |
| **CP00** | Baseline and runtime recovery | **Completed** |
| **CP01** | Foundation repair and platform feasibility | Pending |
| **CP02** | Reliable internship discovery | Pending |
| **CP03** | Candidate intelligence and AI preparation | Pending |
| **CP04** | Real application execution | Pending |
| **CP05** | Company intelligence and Gmail outreach | Pending |
| **CP06** | End-to-end automation | Pending |
| **CP07** | Frontend simplification and cleanup | Pending |
| **CP08** | Production readiness and launch | Pending |

---

## Checkpoint 00 Baseline Inventory

- **Candidate Profile:** `1` profile (`profiles: 1`), existing active resume available.
- **Jobs & Internships:** `4897` total rows in `jobs`; `/api/v1/dashboard/summary` reports `13` active internships (`10` in review, `3` excluded, `0` recommended/eligible).
- **Packages & Approvals:** `4` action packages (`action_packages: 4`), `3` approved internships, `0` email approvals (`email_approvals: 0`).
- **Outreach & Applications:** `1` outreach draft (`outreach_drafts: 1`), `0` email attempts (`email_attempts: 0`), `0` confirmed real applications.

---

## Frontend & Baseline Findings (Mapped to Future Checkpoints)

1. **Companies Screen:** Works and no longer crashes on string/array `technologies` / `internship_opportunities`.
2. **Job Inbox Counts:** `13` discovered, `10` review, `0` recommended; diagnostic count inconsistency between total/active counts (to be reconciled in **CP01/CP02**).
3. **Freshness Alignment:** Frontend 30-day freshness setting vs. hardcoded 7-day Tavily search (`days: 7`) (to be aligned in **CP02**).
4. **Application Packages:** Existing package uses `deterministic_template_v2`; Groq connectivity succeeds in frontend, awaiting explicit user cloud consent and end-to-end wiring (**CP03**).
5. **Active Resume:** Existing active resume is available (**CP03**).
6. **Outreach & Submissions:** Manual outreach workflow requires replacement with verified channel + `gmail.send` OAuth flow (**CP04/CP05**); `0` confirmed real applications.


---

## Checkpoint 01, Batch 01 (CP01-B01) Results — **ACCEPTED**

- **Backend Platform Resolution:** `_resolve_job_source` in `app/services/application_service.py` resolves `JobOccurrence.apply_url` against exact `PERMITTED_DOMAINS`, rejects conflicting URLs, and rejects mismatched client `source_name` overrides.
- **Synthetic Execution Removed:** Removed `synthetic_demo` / `demo-receipt-{pkg.id}` from production; separated `Manual Apply Handoff` (`manual_confirmed=false`) from `Confirm I Have Applied` (`manual_confirmed=true`) in `frontend/src/App.tsx`.
- **Approval & Vacancy Validation:** Enforced `is_archived`, `is_closed`, `verification_status == "expired_closed"`, timezone-aware `application_deadline`, `candidate_revision` matching, and `Job` row-level locking (`with_for_update()`) before consuming approval.
- **Tests:** `tests/test_application.py` + `tests/test_preparation.py` (**6 passed**); `mypy app` (**0 issues**); `npm run build` (**passed**).
- **PostgreSQL Concurrency Test:** **Passed** in an isolated PostgreSQL schema (`cp01_b01_conc_*`, dropped after test): two simultaneous confirmations for the same vacancy produced `[('OK', 'confirmed'), ('ERR', 'Duplicate application blocked: job already has a confirmed or uncertain application.')]` with `CONFIRMED_ROWS: 1` and `CONSUMED_APPROVALS: 1`.

---

## Checkpoint 01, Batch 02 (CP01-B02) Results

- **Gmail Credentials (`app/api/routes.py`):** Updated `/api/v1/email/send` to decrypt `conn.encrypted_tokens` via `get_encryptor().decrypt(...)` instead of raw `json.loads(...)`.
- **Search Credits Concurrency:** Verified in isolated PostgreSQL schema (`cp01_b02_cred_*`, dropped after test) with 1 credit remaining (`599/600`): two simultaneous workers returned `[True, False]` with `FINAL_USED: 600` (`LIMIT: 600`).
- **Dashboard Counts (`app/api/routes.py`):** Updated `get_automation_daily_summary` so `closed_and_expired_internships` counts `Job.is_closed | Job.is_archived | Job.verification_status == "expired_closed"` separately from `excluded` eligibility.

---

## Checkpoint 01, Batch 03 (CP01-B03) Results

- **Scheduled Discovery:** Retired `email_alerts` from `check_and_trigger_scheduled_discovery` in `app/services/scheduler.py` (`retrieval_methods: ["web_search"]`), preserving historical records and Gmail sending.
- **React ErrorBoundary:** Added `ErrorBoundary` in `frontend/src/main.tsx` with recovery button; `npm run build` passed (`dist/assets/index-Bwjr53y7.js 368.66 kB`).
- **Windows Startup Scripts:** Live start/stop/restart script verification was not executed in this turn.

---

## Checkpoint 01, Batch 04 (CP01-B04) — Six-Platform Feasibility Matrix

| Platform | Discovery | Vacancy Details Access | Application Method | Required Access | Fallback |
| --- | --- | --- | --- | --- | --- |
| **Internshala** | Tavily `basic` search (`internshala.com/internship/detail/`) | Public listing HTML (`verify_posting_url_strict`) | `MANUAL` (automated apply API `unknown`) | Candidate browser session | Manual handoff + user confirmation |
| **Naukri** | Tavily `basic` search (`naukri.com/job-listings-`) | Public/JS-rendered listing (often anti-bot/403) | `MANUAL` (automated apply API `unknown`) | Candidate browser session | Manual handoff + user confirmation |
| **Indeed India** | Tavily `basic` search (`in.indeed.com/viewjob`) | Often Cloudflare-gated (`needs_verification`) | `MANUAL` (Indeed Apply requires partner API) | Partner API (unavailable) | Manual handoff + user confirmation |
| **Unstop** | Tavily `basic` search (`unstop.com/internships/`) | Public listing HTML + deadline markers | `MANUAL` (automated apply API `unknown`) | Candidate browser session | Manual handoff + user confirmation |
| **Wellfound** | Tavily `basic` search (`wellfound.com/jobs/`) | Often login/anti-bot gated | `MANUAL` (automated apply API `unknown`) | Candidate browser session | Manual handoff + user confirmation |
| **WorkIndia** | Tavily `basic` search (`workindia.in/jobs/`) | Public listing HTML | `MANUAL` (automated apply API `unknown`) | Candidate browser session | Manual handoff + user confirmation |

**CP02 Priority:** Build **Internshala** and **Unstop** adapters first (cleanest public listing URLs and deadline/stipend markers), followed by **WorkIndia**.

### B04 Official Documentation Citations (2026-12-05)
- **Internshala:** Public internship listings (`internshala.com/internships`); no public candidate-application API documented (`unknown`).
- **Naukri:** Info Edge Terms of Service (`naukri.com/termsconditions`); automated scraping/submission restricted without partner agreement (`unknown`).
- **Indeed India:** Indeed Partner API (`developer.indeed.com`); Indeed Apply requires partner approval, unavailable for unapproved local clients.
- **Unstop:** Public internship listings (`unstop.com/internships`); no public candidate-application API documented (`unknown`).
- **Wellfound:** Wellfound Terms (`wellfound.com/terms`); no public candidate-application API documented (`unknown`).
- **WorkIndia:** Public job listings (`workindia.in`); no public candidate-application API documented (`unknown`).

---

## Checkpoint 02 (CP02) — Discovery Freshness and Cost Control — **ACCEPTED**

- **Configurable Freshness:** `search_platform_vacancies` accepts `days` (default `7`, bounded `1..30`) and `scheduler.py` passes `lookback_days`.
- **Pre-Fetch Closed-Listing Filter:** Known closed, archived, `expired_closed`, or past-deadline `JobOccurrence.apply_url` records are skipped before `verify_posting_url_strict` (avoiding per-listing HTTP fetches).
- **Test:** `test_cp02_freshness_days_and_skip_known_closed_before_fetch` verified `days=14` in Tavily payload and `closed_url not in fetched_urls`.

---

## Checkpoint 03 (CP03) — Candidate Intelligence and AI Preparation — **ACCEPTED**

- **Evidence Grounding (`app/services/preparation_service.py`):** Removed fabricated project fallback; missing skills and projects are surfaced in `missing_information` (`relevant_projects == []` when unverified).
- **Tests:** `test_cp03_evidence_grounding_and_edit_revokes_approval` + `tests/test_preparation.py` + `tests/test_ai_providers.py` + `tests/test_application.py` (**12 passed**); `mypy app` (**0 issues**).

---

## Checkpoint 04 (CP04) — Real Application Execution — **ACCEPTED**

- **Execution & Safety:** `execute_application` (`app/services/application_service.py`) enforces `JobOccurrence` URL validation, `MANUAL`/`ASSISTED`/`UNSUPPORTED` capability branching, `candidate_revision` and `resume_version_id` consistency, and `Job` row-level locking (`with_for_update()`) before consuming approval.
- **Tests:** `tests/test_preparation.py` + `tests/test_ai_providers.py` + `tests/test_application.py` + `tests/test_email.py` (**19 passed**); `mypy app` (**0 issues**); `npm run build` (**passed**).
- **Remaining Blocker:** Live browser UI walkthrough blocked (`playwright` not installed; Chrome `DevToolsActivePort` `ENOENT`).

---

## Checkpoint 05 (CP05) — Company Intelligence and Gmail Outreach — **ACCEPTED**

- **Company & Recruiter Intelligence:** Verified via `tests/test_outreach_intelligence.py` and `tests/test_outreach.py` (official domain evidence, unverified contact separation, outreach draft generation).
- **Gmail Outreach Safety:** Verified via `tests/test_email.py` (`OUTBOUND_KILL_SWITCH`, `DRY_RUN`, `gmail.send` vs `gmail.readonly` scope enforcement, idempotency, approval nonce, and timeout handling).
- **Tests:** `pytest tests/test_outreach.py tests/test_outreach_intelligence.py tests/test_email.py -q` (**8 passed, 1 warning in 13.00s**); `mypy app` (**0 issues**).
- **Pending UI Walkthrough:** Live browser walkthrough remains blocked (`playwright` not installed; Chrome `DevToolsActivePort` `ENOENT`).
