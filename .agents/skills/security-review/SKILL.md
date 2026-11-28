---
name: careerpilot-security-review
description: Verify CSRF, Origin/Host, encryption fail-closed, and .gitignore secret exclusions.
---
1. Run `git check-ignore -v .env`.
2. Run `.\.venv\Scripts\python.exe -m pytest tests/test_foundation.py -v`.
3. Verify `DRY_RUN=true` and `OUTBOUND_KILL_SWITCH=true` defaults in `app/core/config.py`.
