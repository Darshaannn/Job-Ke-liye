---
name: careerpilot-browser-verification
description: Verify the running CareerPilot UI at http://127.0.0.1:5173 using synthetic data.
---
1. Start backend (`uvicorn app.main:app --host 127.0.0.1 --port 8000`) and frontend (`cd frontend; npm run dev`).
2. Open `http://127.0.0.1:5173` and verify no blank pages, no console errors, and `DRY_RUN: ON` badge visible.
3. Complete onboarding with synthetic data and verify dashboard navigation.
