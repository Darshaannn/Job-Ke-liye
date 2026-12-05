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
