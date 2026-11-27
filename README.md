# CareerPilot (Local-First Personal Career Assistant)

CareerPilot is a single-user, local-first career assistant built with **Python 3.14 / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 18** and **React / TypeScript / Vite**.

## Key Features (Implemented)
- **Encrypted Local Profile & Preferences:** Fernet encryption backed by OS keyring; fail-closed synthetic mode.
- **Deterministic Matching & Ranking:** Hard eligibility gates (`ELIGIBLE` / `REVIEW` / `EXCLUDED`), word-boundary skill taxonomy (`java` != `javascript`), and `scikit-learn` TF-IDF ranking.
- **Live Command Centre:** React/TypeScript/Vite UI with SSE (`/api/v1/events`, `Last-Event-ID` replay) and safety controls.
- **Immutable Action Packages:** Offline template drafting grounded in verified fact IDs, SHA-256 payload/attachment hashes, and one-time approval nonces.
- **Policy-Gated Outreach & Execution:** Verified-recipient & opt-out enforcement, `DRY_RUN=true` default, outbound kill switch, manual handoff, and synthetic demo adapter.
- **Truthful Analytics:** Explicit denominators, skill-gap frequency, and formula-safe CSV export.

## Quick Start
See [docs/OPERATIONS.md](docs/OPERATIONS.md) for Windows PowerShell setup and run commands.
