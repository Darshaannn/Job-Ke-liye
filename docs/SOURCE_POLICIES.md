# CareerPilot — Source Policies (Deny-by-Default)

*Check Date: 2026-11-27 (from `START_HERE.md` reference list; live network not accessed during Phase 00).*

## 1. Policy Matrix
| Source | Read Method | Write / Submit Method | Owner Approval Required | Per-Source Limits / Notes |
|---|---|---|---|---|
| **Greenhouse** | `GET` on approved public board identifiers | **Disabled** (no `POST` without separate documented authorization & owner approval) | Yes (per board) | Public GET is not application authorization. |
| **Lever** | `GET` on approved public postings API | **Disabled** (manual handoff) | Yes (per board) | No automated submission. |
| **Ashby** | `GET` on approved public job posting API | **Disabled** (manual handoff) | Yes (per board) | No automated submission. |
| **LinkedIn** | **Manual-only** (user-owned alerts / manual import) | **Manual-only** (user opens page & submits/sends) | N/A | No browser bots, DOM scraping, automated lookup, connection requests, or messaging. |
| **Wellfound** | **Manual-only** (manual import) | **Manual-only** | N/A | No scraping or automated apply. |
| **Indeed** | **Manual-only** (manual import) | **Manual-only** | N/A | No scraping or automated apply. |
| **Synthetic Demo Adapter** | Local mock data | Local dry-run / simulated submission | Dev/Test only | Used to prove end-to-end flow without external writes. |
| **Unknown Sources** | **Disabled** | **Disabled** | N/A | Fail-closed by default. |

## 2. Verification Note
- Reference documentation links are recorded in `CareerPilot_Codex_Pack/START_HERE.md`.
- Source policies must be re-verified against live documentation before enabling any live read-only adapter in Phase 02+.
