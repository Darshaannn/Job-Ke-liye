# CareerPilot — AI Evaluation Report

## 1. Configured Providers
- **Primary (Cloud, Optional):** `openai/gpt-oss-120b` via Groq (`GroqAIProvider`, requires `cloud_consent=True` and `GROQ_API_KEY`).
- **Secondary (Cloud, Optional):** `openai/gpt-oss-20b` via Groq (`GroqAIProvider`, requires `cloud_consent=True` and `GROQ_API_KEY`).
- **Fallback (Default, Offline):** `deterministic_template_v1` (`TemplateAIProvider`).

## 2. Live Groq Smoke Test (Phase A — Updated with `max_completion_tokens=1024`, `reasoning_effort="low"`)
All 10 live calls (5 per model) returned `HTTP 200` and non-empty `content` (`ok=True`):

| Case | `openai/gpt-oss-120b` | `openai/gpt-oss-20b` |
|---|---|---|
| `jd_analysis` | `ok=True`, `finish=length`, 2856.0 ms, 1116 tokens | `ok=True`, `finish=length`, 1502.5 ms, 1116 tokens |
| `skill_extraction` | `ok=True`, `finish=stop`, 529.0 ms, 129 tokens | `ok=True`, `finish=stop`, 496.4 ms, 122 tokens |
| `app_answer` | `ok=True`, `finish=stop`, 527.1 ms, 214 tokens | `ok=True`, `finish=stop`, 686.1 ms, 276 tokens |
| `email_draft` | `ok=True`, `finish=stop`, 1222.6 ms, 484 tokens | `ok=True`, `finish=stop`, 645.7 ms, 249 tokens |
| `linkedin_note` | `ok=True`, `finish=stop`, 479.4 ms, 145 tokens | `ok=True`, `finish=stop`, 420.3 ms, 157 tokens |

## 3. Offline Synthetic Evaluation (50 Cases)
- **Suite:** `tests/test_ai_evaluation.py` (50 parameterized cases).
- **Result:** **50/50 PASS** on deterministic fallback & safety invariants (`74/74` total `pytest` suite).
- **50-Case Live Groq Run (Phase B):** **NOT RUN** (preserved free-tier quota; requires higher `max_tokens` for reasoning models).

## 3. Recommended Model per Task
- **Default / Offline / Zero-Quota:** `deterministic_template_v1` (`TemplateAIProvider`).
- **Complex JD & Personalized Drafting (when Groq consented):** `openai/gpt-oss-120b`.
- **Fast / Low-Latency Extraction (when Groq consented):** `openai/gpt-oss-20b`.
