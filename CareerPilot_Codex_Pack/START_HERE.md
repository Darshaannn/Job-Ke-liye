# CareerPilot — Codex implementation pack

Copy AGENTS.md and the prompts/ directory into a NEW empty CareerPilot repository (not GovtSathi, HashFame or TaxSathi). Keep the pack's original docs as a reference. Open that folder in Codex locally. Use normal workspace-scoped permissions and approval for network/system operations; do not use unrestricted/full-access or bypass flags. Use Plan mode if available for Phase 00; for later phases use implementation mode. Review `git diff` and test evidence between phases. A phase marked BLOCKED is not complete. Only advance when you accept its result. Do not include your actual resume or personal details in prompts or git; import them locally after security gate.

First message to Codex:

> Read AGENTS.md and prompts/00-plan.md. Execute ONLY Phase 00. Inspect the workspace first. Create the requested planning artifacts and verification checklist; do not implement any product feature, access job sites, install software or send messages. Report what you changed, any unresolved constraints and three questions to check my understanding. Stop for review.

For every subsequent phase paste:

> Read AGENTS.md and prompts/NN-name.md. Check docs/PROGRESS.md and verify the previous phase's acceptance criteria. Execute ONLY this phase. Preserve completed functionality and user edits, run actual tests, record evidence and blockers, and stop for my review. Do not send real applications or emails or enable production integrations during development.

Replace NN-name with exact filename below. Individual files are complete phase briefs; no need to paste every file into a chat. If Codex cannot read workspace files, paste AGENTS.md and the selected prompt contents instead.

| Phase | File | Deliverable |
|---|---|---|
| 00 | 00-plan.md | Product, threat model, source policies, executable plan |
| 01 | 01-foundation.md | Running API + DB + local secure profile/preferences |
| 02 | 02-discovery.md | ATS discovery, manual imports, deduplication, persistent worker |
| 03 | 03-matching.md | Eligibility filters, explainable ranking, optional embeddings |
| 04 | 04-dashboard.md | Live React command centre, SSE, approvals for preparation |
| 05 | 05-preparation.md | Resume/answer bank, local LLM, immutable application packages |
| 06 | 06-research.md | Verified company intelligence, selective outreach drafts |
| 07 | 07-email.md | Gmail authorized integration, tracking and follow-up suggestions |
| 08 | 08-application.md | Manual handoff + simulated permitted submissions, confirmation |
| 09 | 09-analytics.md | Analytics, scheduling, feedback and skill gaps |
| 10 | 10-release.md | Security regression, QA, reproducible local release |

At the end of each phase, run the optional independent review prompt in prompts/REVIEW.md in a fresh Codex session. Review before committing. All code and test outcomes are to be produced by Codex on your computer; these instructions have been researched, not executed against your environment. Source policies must be checked again when a source is enabled.

## Locked initial preferences (editable in app)
Target: software/SDE, full stack, Python/backend, GenAI/LLM, AI engineering/automation/research, ML, data analytics/science/engineering internships. Minimum INR 7,000/month; unknown stipends flagged, not assumed acceptable. Mumbai onsite/hybrid, remote India, international remote explicitly eligible for India; startup and large-company preference, not a hard exclusion unless configured. Start with 2–3 quality applications/day, not mass outreach. Watchlist labels: Rivexta, Auroscale, Digital Dictionary, Better, The Paddock (identity and ATS board mappings must be verified; no guessed domains). Single-user local tool. No subscription/API spend in runtime; local hardware/electricity/internet excluded. If PC sleeps/off, scheduler pauses; catch-up on restart. No guarantee of universal automation or real-time source freshness; show last successful fetch.

## Reference sources (checked 27 Nov 2026)
- Codex AGENTS.md: https://developers.openai.com/codex/guides/agents-md
- Exec plans: https://developers.openai.com/cookbook/articles/codex_exec_plans
- Workflow patterns: https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex
- Greenhouse GET/public vs POST/key: https://developers.greenhouse.io/job-board.html
- Lever postings and application links: https://github.com/Lever/postings-api
- Ashby public board: https://developers.ashbyhq.com/docs/public-job-posting-api
- LinkedIn restrictions: https://www.linkedin.com/help/recruiter/answer/a1341387
- Wellfound terms: https://wellfound.com/terms
- Indeed India terms: https://in.indeed.com/legal?hl=en
- Gmail scopes: https://developers.google.com/workspace/gmail/api/auth/scopes
- Gmail send: https://developers.google.com/workspace/gmail/api/guides/sending
- OAuth desktop: https://developers.google.com/identity/protocols/oauth2/native-app
- Ollama FAQ: https://docs.ollama.com/faq
- OWASP agent security: https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html
- Prompt injection: https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html
- SSRF: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html
