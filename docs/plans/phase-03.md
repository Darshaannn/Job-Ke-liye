# Phase 03 Plan — Eligibility, Ranking & NLP Evaluation

## Scope
Build a deterministic eligibility pipeline, skill taxonomy & alias mapper (e.g. `java` != `javascript`), TF-IDF + cosine similarity baseline ranker (`scikit-learn`), `Job` & `Match` persistence, and `/api/v1/jobs/{id}/match` + `/api/v1/matches` endpoints.

## Decisions
1. **Minimal `Job` Model:** Since Phase 02 (`discovery`) is still pending, we introduce a minimal `jobs` table compatible with `docs/DATA_MODEL.md` so matching can be tested end-to-end.
2. **Deterministic Eligibility Gates (Hard Filters Override Score):**
   - `EXCLUDED`: confirmed hard conflict (e.g., stipend < 7000 INR/month, non-internship, ineligible location like US-only remote).
   - `REVIEW`: any unknown location, unknown stipend, or unclear eligibility (never silently passes).
   - `ELIGIBLE`: all required gates pass.
3. **Weighted Heuristic Score (0–100, sum = 100):**
   - Skills: 35 | Projects: 25 | Experience: 15 | Education/Eligibility: 10 | Location/Stipend: 10 | Freshness: 5.
   - TF-IDF + cosine similarity contributes to the semantic overlap within skills/projects, with deterministic ranker version `v1.0.0`.
4. **Opt-in Embeddings:** Disabled by default (`sentence-transformers` not required); baseline works 100% offline with `scikit-learn`.

## Tasks
- [x] Install `scikit-learn` in `.venv`.
- [ ] Add `Job` and `Match` models (`app/models/matching.py`) and Alembic migration `0002_jobs_and_matches.py`.
- [ ] Implement `app/services/matching_service.py` (taxonomy, eligibility gates, TF-IDF ranker, explainable output).
- [ ] Add `app/schemas/matching.py` and routes in `app/api/routes.py` (`POST /api/v1/jobs/{id}/match`, `GET /api/v1/jobs/{id}/match`, `GET /api/v1/matches`).
- [ ] Add comprehensive unit & integration tests in `tests/test_matching.py` (including 20-item synthetic evaluation corpus).
- [ ] Run `pytest`, `mypy`, and update `docs/PROGRESS.md`.
