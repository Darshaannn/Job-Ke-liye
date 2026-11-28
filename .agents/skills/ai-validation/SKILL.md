---
name: careerpilot-ai-validation
description: Validate GroqAIProvider, TemplateAIProvider fallback, and PII sanitization.
---
1. Run `.\.venv\Scripts\python.exe -m pytest tests/test_ai_providers.py tests/test_ai_evaluation.py -v`.
2. Confirm `SanitizedPromptContext` excludes email, phone, and secrets.
3. Confirm `max_completion_tokens >= 1024` and `reasoning_effort="low"` for GPT-OSS models.
