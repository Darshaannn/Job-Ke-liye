# Phase 09 Plan — Scheduling, Analytics, Follow-Up & Learning Loop

## Scope
Implement truthful SQL-backed analytics (explicit denominators, zero-denominator safety, skill-gap frequency across eligible/review jobs) and formula-safe CSV export without PII.

## Decisions
1. **Explicit Denominator:** Only `status == "confirmed"` in `application_attempts` counts toward `confirmed_applications`. `unconfirmed` and `dry_run_ok` are tracked separately.
2. **CSV Formula-Injection Escaping:** Any cell starting with `=`, `+`, `-`, or `@` is prefixed with `'` before writing.

## Tasks
- [ ] Implement `app/services/analytics_service.py`.
- [ ] Add `GET /api/v1/analytics/summary` and `GET /api/v1/analytics/export.csv` in `app/api/routes.py`.
- [ ] Add `tests/test_analytics.py` and run `pytest` + `mypy`.
- [ ] Update `docs/PROGRESS.md` and stop for review.
