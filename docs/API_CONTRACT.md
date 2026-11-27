# CareerPilot — API Contract (`/api/v1`)

## 1. Conventions & Security Headers
- **Base URL:** `http://127.0.0.1:<port>/api/v1`
- **Auth & CSRF:** Local session cookie (`HttpOnly`, `SameSite=Strict`) + CSRF token header (`X-CSRF-Token`) on all state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`).
- **Origin/Host Validation:** Requests with non-loopback `Host` or disallowed `Origin` are rejected (`403 Forbidden`).
- **Error Envelope:**
  ```json
  {
    "error": {
      "code": "STRING_CODE",
      "message": "Human-readable message (no secrets/PII)",
      "details": {}
    }
  }
  ```
- **Pagination:** Cursor or `limit` (default 20, max 100) + `offset`.

## 2. Implemented / Phase-Targeted Endpoints
| Endpoint | Verb | Phase | Purpose |
|---|---|---|---|
| `/health` | `GET` | 01 | Liveness & DB connectivity check |
| `/profile` | `GET`, `PUT` | 01 | Read/update encrypted local profile & preferences |
| `/controls/discovery-pause` | `POST` | 01 | Pause/resume read-only discovery |
| `/controls/kill-switch` | `POST` | 01 | Emergency outbound kill switch (blocks all external writes) |
| `/sources` | `GET`, `POST` | 02 | List/configure approved ATS boards & manual imports |
| `/jobs` | `GET` | 02 | List normalized jobs with pagination & filters |
| `/matches` | `GET`, `POST` | 03 | List ranked matches; trigger deterministic re-score |
| `/events/stream` | `GET` | 04 | SSE stream with `Last-Event-ID` reconnection support |
| `/packages` | `POST`, `GET` | 05 | Create/inspect immutable Action Package |
| `/packages/{id}/approve` | `POST` | 05 | Server-side approval bound to payload/attachment hashes & nonce |
| `/outreach/drafts` | `GET`, `POST` | 06 | *Planned:* Company intelligence & selective outreach drafts |
| `/oauth/gmail/*` | `GET`, `POST` | 07 | *Planned:* Local Gmail OAuth flow & revoke |
| `/applications/{id}/execute` | `POST` | 08 | *Planned:* Execute manual handoff or dry-run/permitted submission |
| `/analytics/summary` | `GET` | 09 | *Planned:* Funnel & skill-gap metrics |

*Note: Endpoints marked "Planned" return `501 Not Implemented` or are not registered until their respective phase.*

## 3. Controls: Discovery Pause vs. Outbound Kill Switch
- **Discovery Pause (`discovery_paused`):** Stops scheduled read-only ATS fetches. Does not affect local review or preparation.
- **Outbound Kill Switch (`outbound_kill_switch`):** Immediately blocks all external write attempts (submissions, emails) at the final execution boundary, regardless of `DRY_RUN` or existing approvals.
