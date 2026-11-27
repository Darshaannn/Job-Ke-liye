# CareerPilot — Product Specification

## 1. Problem & Persona
- **Persona:** Single student/early-career developer on Windows (local-first, zero paid runtime APIs/hosting).
- **Problem:** Finding relevant internships (SDE, full stack, Python/backend, GenAI/LLM, AI engineering/automation/research, ML, data analytics/science/engineering) across fragmented job boards and company ATS pages is noisy, repetitive, and error-prone. Automated "apply-bot" tools violate platform terms, fabricate claims, or spam recruiters.
- **Solution:** A local-first personal career assistant with permission-aware job discovery, deterministic evidence-based matching, a live command-center dashboard, human-approved application preparation, and selective professional outreach.

## 2. Locked Initial Preferences (Editable in App)
- **Target Roles:** Software/SDE, full stack, Python/backend, GenAI/LLM, AI engineering/automation/research, ML, data analytics/science/engineering internships.
- **Compensation:** Minimum INR 7,000/month; unknown stipends are flagged for review, never assumed acceptable.
- **Locations:** Mumbai (onsite/hybrid), Remote India, International Remote explicitly eligible for India.
- **Company Size:** Startup and large-company preference (soft preference, not a hard exclusion unless configured).
- **Pacing:** 2–3 quality applications/day; no mass outreach.
- **Initial Watchlist Labels:** Rivexta, Auroscale, Digital Dictionary, Better, The Paddock (identities and ATS board mappings must be verified; no guessed domains).

## 3. Core Separation of Concerns (4 Distinct Gates)
1. **Discovery (Read-Only):** Fetching permitted public ATS boards or importing user-owned alerts/manual entries.
2. **Preparation Approval:** Approving tailored resume/answer drafts and assembling an immutable **Action Package** (hash-locked).
3. **External Submission Authorization:**
   - *Manual-only sources* (LinkedIn, Wellfound, Indeed, unknown): User manually opens the job/contact page and submits/sends; CareerPilot records the handoff and user-confirmed outcome.
   - *Permitted ATS / Demo Adapter*: Disabled by default (`DRY_RUN=true`). Requires explicit documented permission, owner approval for a named employer destination, and server-side approval bound to payload/attachment hashes.
4. **Outreach Authorization:** Separate from employer applications. Speculative outreach must never claim an application was submitted when none was. Default: at most 1 relevant contact per company and at most 1 follow-up; opt-outs honored immediately.

## 4. Scope Across Versions (V1–V4)
- **V1 (Foundation & Discovery — Phases 01–02):** Local API + PostgreSQL + encrypted profile/preferences + ATS discovery (Greenhouse/Lever/Ashby GET on approved boards) + manual import + deduplication + persistent worker.
- **V2 (Matching, Dashboard & Preparation — Phases 03–05):** Deterministic eligibility filters, explainable ranking, React/Vite live dashboard with SSE, resume/answer bank, optional local Ollama drafting, immutable Action Packages.
- **V3 (Research, Email & Application — Phases 06–08):** Verified company intelligence, selective outreach drafts, Gmail OAuth integration (draft/send/track with dry-run & kill switch), manual handoff + synthetic demo submission adapter, confirmation tracking.
- **V4 (Analytics & Release — Phases 09–10):** Funnel analytics, catch-up scheduling, feedback/skill-gap insights, security regression suite, reproducible local release.

## 5. Exact Non-Goals
- No paid runtime APIs, cloud hosting, Redis, Kafka, Kubernetes, or multi-agent frameworks.
- No browser bots, DOM scraping, automated LinkedIn lookup/messaging, CAPTCHA solving, anti-detection, or cookie extraction.
- No bulk contact sending, contact guessing/enrichment from private data, or automatic acceptance of offers/interviews/assessments/legal declarations/payments.
- No real PII or credentials in repo, fixtures, logs, or commits.

## 6. UI Screens & Data Sharing Model
- **Screens:**
  1. *Command Centre (Dashboard):* Live SSE activity feed, discovery pause vs. outbound kill-switch status, daily pacing counter.
  2. *Jobs & Matches:* Filterable list with eligibility reasons, unknown-stipend flags, and source badges.
  3. *Preparation Studio:* Resume/answer bank, diff view, Action Package preview + server-side approval.
  4. *Applications & Outreach:* Manual handoff checklist, confirmation status (`UNCONFIRMED` / `CONFIRMED`), outreach thread tracker.
  5. *Profile & Settings:* Encrypted local profile, preferences, source policies, local export/delete, OAuth revoke.
- **Data Sharing Model:** Single-user local-only. Private profile/PII is stored separately from public job data, encrypted at rest, and never transmitted externally without explicit per-package server-side approval (and `DRY_RUN=false`).
