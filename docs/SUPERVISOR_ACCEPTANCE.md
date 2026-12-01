# CareerPilot independent acceptance record

## 1 December 2026 · Windows runtime baseline

**Release decision — open at checkpoint 2.** The platform directory passed independent browser and API verification after the backend restart and frontend correction. Legacy company scans and inconsistent counts are under review. Genuine retrieval and application workflows still require verification. The table below records the original, pre-restart baseline.

The local main branch and the GitHub main branch both resolved to `c0416abb702dd69d14fb1381307c0946b5ed3ce0`. The working tree was clean before this record was created. The backend's exact loaded Git SHA is unknown.

| Check | Evidence | Status |
| --- | --- | --- |
| Local workspace | PowerShell 7.6.9 on Windows, repository and virtual environment present at the specified project path | INTEGRATION TESTED |
| Backend | Loopback port 8000, Python PID 7052, started 10:35:36 IST. Readiness returned HTTP 200 and identified careerpilot_dev. OpenAPI identified CareerPilot Local API 0.1.0. | LIVE API VERIFIED |
| Frontend | Loopback port 5173, Node PID 15172, started 10:35:44 IST. HTTP 200 served the CareerPilot title, Vite client and App.tsx module. | LIVE API VERIFIED |
| Migration | PostgreSQL 18.6. Alembic current, heads and the development database version row agreed on 93a4c1d2e5f6. | INTEGRATION TESTED |
| Authentication and controls | The Vite session bootstrap issued a cookie. Authenticated GET /api/v1/controls returned HTTP 200 through ports 8000 and 5173. Effective dry_run and outbound_kill_switch were true. | LIVE API VERIFIED |
| Runtime routes | Running OpenAPI had 70 paths. The checkout's app generated 73 paths without starting its scheduler. Only the platform directory, platform toggle and platform-search paths were absent on the listener. Authenticated HEAD on the directory returned 404 on both ports. The same probe on controls returned 405 and advertised GET. | REGRESSION FOUND |
| Directory error handling | The served App.tsx converts a failed platforms request to an empty array and renders its length. The platform routes file was last saved at 10:48:53 IST, after backend startup. The launcher accepts an occupied port without checking the route contract. | REGRESSION FOUND |
| Browser and IDE | The user reported the visible zero. Independent browser rendering and the browser Network panel are pending. The Carrier Sathi Antigravity window was present, but desktop access approval timed out. Agent activity, chat and terminal output could not be verified. | BLOCKED |

### Database snapshot before the platform GET

At 15:13:46 IST, one repeatable-read, read-only transaction on careerpilot_dev recorded the following counts.

| Measure | Result |
| --- | ---: |
| Platform registry rows | 0 (empty ID list) |
| Jobs | 4,881 |
| Active jobs (open and unarchived) | 2 |
| Archived jobs | 4,879 |
| Closed jobs (all also archived) | 8 |
| Excluded matches, all history / active | 4,881 / 2 |
| Eligible / needs review | 0 / 0 |
| Approved opportunities | 2 (both active and excluded) |
| Enabled historical sources / total | 0 / 32 |
| Pending, running or cancelling tasks | 0 |
| Non-revoked Gmail connections with stored tokens | 0 |

Discovery was enabled in the authenticated controls response. No task was executing in the snapshot. The approval decisions above are historical user actions. The opportunities require revalidation before preparation.

Read-only checks of careerpilot_test found revision 71234eafc172 and no platforms table. An isolated backend needs the platform schema before directory write tests. Database identity must be verified through that backend before any fixture writes. No fixtures or migrations ran during this investigation.

### Checkpoint 1 acceptance gate

- [x] Compare local and live remote commits, inspect the working tree, listeners and migrations, and capture development counts before platform initialization.
- [x] Identify the missing live routes and the served frontend code responsible for the misleading count.
- [x] The user approved restarting the normal backend and calling the platform directory, including initialization of six missing rows. Immediately before the attempted restart, the listener on port 8000 was Python PID 7052, the registry was empty, and zero of three tasks were active. Windows denied the process stop. The session's permission policy rejected elevation before a prompt could be shown.
- [x] Independently opened Live Discovery through Vite before the restart. The browser rendered “Job Platforms (0)” with no cards while the live OpenAPI contract lacked the directory route.
- [x] Following the user-run restart at 16:21 IST, the API on port 8000 (PID 11236) served 73 paths. Vite on port 5173 retained PID 15172. Authenticated directory requests through both ports returned HTTP 200. The database contained six rows. Enabled IDs were `internshala`, `unstop`, `naukri` and `indeed`. Disabled IDs were `wellfound` and `workindia`. All six reported `Email alerts setup required`. Effective dry run and outbound kill switch were both enabled.
- [x] Reloaded the Vite frontend and opened Live Discovery. The browser showed “Job Platforms (6)” and six cards whose checkboxes matched the database. Read-only checks before restart and after opening the page both found three historical tasks and zero active tasks.
- [x] After the user brought Antigravity to the foreground, the Carrier Sathi project was visible. The IDE showed one task running and its integrated terminal showed PID 11236 serving a successful platform directory GET. The IDE task is separate from CareerPilot's database task queue.
- [x] Independently built and type-checked Antigravity's saved frontend correction. Exercised the actual frontend and API on loopback using a new schema inside a rollback-only PostgreSQL transaction in `careerpilot_test`. Verified the backend's database identity through its readiness endpoint before creating fixtures. The production scheduler and external calls were excluded from this directory test.
- [x] Verified delayed first load, six-card success, genuine empty success, a simulated 503 and a truncated HTTP response. On each refresh failure the six selected cards remained visible with an accessible error. The request trace showed exactly one `GET /api/v1/platforms` for each click of Retry. The second retry restored the healthy directory. The original build showed zero during loading and discarded cards on both failures.
- [x] Verified Deselect All, a single selection, multiple selections, persistence after page reload and Select All. One forced toggle failure preserved its prior checkbox value. A partially successful bulk operation reported Wellfound and matched the saved selection. No discovery task was created. The normal frontend still displayed the four originally enabled choices and two disabled choices.

### Checkpoint 2 — retiring legacy company discovery

The normal frontend still displayed Single Company Board Scan. The Overview and Inbox shortcuts called the legacy scan handler. In the same baseline, the dashboard counted 4,881 excluded matches and analytics counted 4,881 total matches. The active inbox counted 2. Read-only PostgreSQL checks found 4,879 archived jobs, 32 archived and disabled legacy sources, and two preserved approved opportunities requiring revalidation. Both approvals were on open, unarchived jobs. Antigravity received this correction; checkpoint 2 requires a saved implementation and independent checks.

The first revision removed the scan form. In an isolated browser, both shortcuts opened the six-platform directory without posting a discovery request. In an isolated API run the two retired scan routes returned HTTP 410, the queue gained no task, and the dashboard and inbox agreed on active match counts. Four checks still failed on this revision:

| Check | Observed with five synthetic jobs | Required result |
| --- | --- | --- |
| Analytics total | Five matches, including one archived job and one closed job | Three active matches |
| Analytics eligible or review | Four matches | Two active eligible or review matches |
| Actionable queue | Included the archived approval and the active approval awaiting revalidation | Only the active, revalidated opportunity |
| Re-enable an archived board through the old source endpoint | HTTP 201 and the archived board became enabled | Leave the retired board disabled |

The history query retained all four approval decisions in this fixture. Each run used a separate test-database transaction and rolled it back.

**Shared test database incident.** An intermediate Antigravity regression fixture derived its destination by replacing a database name in a URL and called `Base.metadata.drop_all()` on the default schema. The supervisor requested its replacement before another run. The shared test database had no platforms table at baseline. A read-only check after the IDE's test run found a platforms table, the original Alembic version marker and four jobs, all identifiable as checkpoint 2 fixtures. The prior contents of its other tables are unknown. No restoration was attempted. A separate read-only check of `careerpilot_dev` found its original 4,881 jobs, six initialized platforms and three tasks.

**Isolated retest passed.** Antigravity removed the persistent database reset. The saved test fixture uses an in-memory database, disables the scheduler, and injects a fake encryption service. Its three tests passed via the ordinary pytest entry point. A separate rollback-only PostgreSQL run passed all 18 assertions at 17:00 IST, including active dashboard/inbox/diagnostic/analytics totals, actionable queue membership, retained approval history, both retired scan routes, zero task creation, unchanged discovery controls, preserved rows, and protection against both re-enabling and verifying an archived board. The verification provider was mocked. The two frontend shortcuts navigated to the platform directory. At the last check the normal backend still advertised HTTP 202 for the retired bulk scan, so a user-run restart and live checks remain necessary.

The related discovery, discovery-intelligence, retirement, dashboard and analytics test set passed all 11 tests after the original legacy test was updated for HTTP 410. TypeScript checking passed. The normal frontend displayed the revised Find Internships actions and the retired form was absent. At 17:04 IST the normal backend still served its earlier contract.

Checkpoints 3–16 are pending. Real retrieval, Gmail authorization, personalized AI, application submission and release benchmarks were not exercised in this baseline.

### Reproduction references

Commands included `git rev-parse HEAD`, `git status --short --branch`, `.\.venv\Scripts\python.exe -m alembic current`, `.\.venv\Scripts\python.exe -m alembic heads` and `netstat -ano -p tcp`. Remote main was independently resolved through GitHub. HTTP probes used the normal local session and the Vite origin. No session values, credentials or candidate facts are included here.

Relevant files include `app/api/routes.py`, `app/main.py`, `app/services/platform_service.py`, `app/services/profile_service.py`, `app/core/security.py`, `frontend/src/App.tsx`, `frontend/src/api/client.ts`, `frontend/vite.config.ts`, `start_careerpilot.ps1` and `alembic/versions/93a4c1d2e5f6_platform_first_discovery_and_archive.py`.
