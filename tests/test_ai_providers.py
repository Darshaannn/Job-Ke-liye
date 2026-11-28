import pytest
from app.models.matching import Job
from app.services.ai_provider import (
    GroqAIProvider,
    OllamaAIProvider,
    SanitizedPromptContext,
    TemplateAIProvider,
)


def _sample_job() -> Job:
    return Job(
        canonical_hash="ai-test-1",
        company_name="Acme",
        title="Python Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_hybrid",
        stipend_min=15000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="FastAPI",
    )


def test_template_provider_default():
    job = _sample_job()
    ctx = SanitizedPromptContext(
        job_title=job.title,
        company_name=job.company_name,
        verified_facts=[(1, "skill", "Python")],
    )
    res = TemplateAIProvider().generate_draft(job, ctx)
    assert res.model_id == "deterministic_template_v1"
    assert 1 in res.cited_fact_ids


def test_groq_requires_consent_and_falls_back_on_error():
    job = _sample_job()
    ctx = SanitizedPromptContext(
        job_title=job.title,
        company_name=job.company_name,
        verified_facts=[(1, "skill", "Python")],
    )
    no_consent = GroqAIProvider(api_key="gsk_test", cloud_consent=False)
    with pytest.raises(PermissionError):
        no_consent.generate_draft(job, ctx)

    # Missing key falls back to template
    no_key = GroqAIProvider(api_key=None, cloud_consent=True)
    res = no_key.generate_draft(job, ctx)
    assert res.model_id == "deterministic_template_v1"


def test_ollama_falls_back_when_unavailable():
    job = _sample_job()
    ctx = SanitizedPromptContext(
        job_title=job.title,
        company_name=job.company_name,
        verified_facts=[(1, "skill", "Python")],
    )
    res = OllamaAIProvider(timeout_s=0.1).generate_draft(job, ctx)
    assert res.model_id == "deterministic_template_v1"
    assert any("Ollama unavailable" in w for w in res.warnings)


def test_ai_status_never_exposes_groq_key(monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("GROQ_API_KEY", "gsk_super_secret_do_not_leak")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            client.post("/api/v1/auth/session")
            res = client.get("/api/v1/ai/status")
            assert res.status_code == 200
            assert res.json()["groq_configured"] is True
            assert "gsk_super_secret_do_not_leak" not in res.text
    finally:
        get_settings.cache_clear()
