from abc import ABC, abstractmethod
import httpx
from pydantic import BaseModel
from app.models.matching import Job
from app.schemas.preparation import DraftResult
from app.services.preparation_service import build_offline_draft


class SanitizedPromptContext(BaseModel):
    """Context passed to any AI provider; strictly free of email, phone, or secrets."""

    job_title: str
    company_name: str
    verified_facts: list[tuple[int, str, str]]


class AIProvider(ABC):
    """Common interface for interchangeable AI providers."""

    @abstractmethod
    def generate_draft(self, job: Job, ctx: SanitizedPromptContext) -> DraftResult:
        ...


class TemplateAIProvider(AIProvider):
    """Default deterministic offline template engine (zero RAM/API cost)."""

    def generate_draft(self, job: Job, ctx: SanitizedPromptContext) -> DraftResult:
        return build_offline_draft(job, ctx.verified_facts)


class GroqAIProvider(AIProvider):
    """Recommended optional cloud provider for low-memory PCs (requires explicit consent)."""

    ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str | None,
        cloud_consent: bool = False,
        model: str = "llama-3.1-8b-instant",
        timeout_s: float = 15.0,
    ) -> None:
        self.api_key = api_key
        self.cloud_consent = cloud_consent
        self.model = model
        self.timeout_s = timeout_s
        self._fallback = TemplateAIProvider()

    def generate_draft(self, job: Job, ctx: SanitizedPromptContext) -> DraftResult:
        if not self.cloud_consent:
            raise PermissionError("Explicit cloud AI consent is required before using Groq.")
        if not self.api_key:
            return self._fallback.generate_draft(job, ctx)

        facts_text = "\n".join(f"- [{fid}] {k}: {v}" for fid, k, v in ctx.verified_facts[:8])
        job_desc = (job.description_text or "")[:1200]
        prompt = (
            f"You are drafting an honest internship cover note for a student candidate.\n"
            f"Target Position: {ctx.job_title} at {ctx.company_name}\n"
            f"Job Description Excerpt: {job_desc}\n\n"
            f"Use ONLY these verified candidate facts:\n{facts_text}\n\n"
            "Strict Instructions:\n"
            "- Tone: Professional, sincere, concise (150-250 words).\n"
            "- Explicitly mention candidate skills that match the job description.\n"
            "- Absolutely DO NOT hallucinate experience, degrees, projects, or achievements not in the verified facts.\n"
            "- Return only the cover letter text, no preamble or sign-off placeholders."
        )
        try:
            with httpx.Client(timeout=self.timeout_s, follow_redirects=False) as client:
                resp = client.post(
                    self.ENDPOINT,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_completion_tokens": 1024,
                        "temperature": 0.2,
                        "stream": False,
                    },
                )
                if resp.status_code == 429:
                    res = self._fallback.generate_draft(job, ctx)
                    res.warnings.append("Groq free-tier rate limit (429); fell back to deterministic template.")
                    res.model_id = "template_fallback_due_to_quota"
                    return res
                resp.raise_for_status()
                data = resp.json()
                text = (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if not text or len(text) < 50:
                    res = self._fallback.generate_draft(job, ctx)
                    res.warnings.append("Groq returned empty or truncated response; fell back to template.")
                    res.model_id = "template_fallback_empty_groq"
                    return res

                return DraftResult(
                    cover_letter=text[:4000],
                    cited_fact_ids=[fid for fid, _, _ in ctx.verified_facts],
                    unknown_questions=["Confirm stipend/compensation expectations"]
                    if job.stipend_min is None
                    else [],
                    warnings=["Generated via Groq Cloud; human review required before submission."],
                    model_id=f"groq:{self.model}",
                    prompt_version="groq_v2_honest",
                )
        except Exception as exc:
            res = self._fallback.generate_draft(job, ctx)
            res.warnings.append(f"Groq API error ({type(exc).__name__}); fell back to deterministic template.")
            res.model_id = "template_fallback_api_error"
            return res


class OllamaAIProvider(AIProvider):
    """Optional local Ollama provider (loopback-only, never auto-downloads models)."""

    ENDPOINT = "http://127.0.0.1:11434/api/generate"

    def __init__(self, model: str = "llama3.2:1b", timeout_s: float = 15.0) -> None:
        self.model = model
        self.timeout_s = timeout_s
        self._fallback = TemplateAIProvider()

    def generate_draft(self, job: Job, ctx: SanitizedPromptContext) -> DraftResult:
        try:
            with httpx.Client(timeout=self.timeout_s, follow_redirects=False) as client:
                resp = client.post(
                    self.ENDPOINT,
                    json={"model": self.model, "prompt": f"Draft for {ctx.job_title}", "stream": False},
                )
                resp.raise_for_status()
                text = resp.json().get("response", "")
                if not text:
                    return self._fallback.generate_draft(job, ctx)
                return DraftResult(
                    cover_letter=text[:4000],
                    cited_fact_ids=[fid for fid, _, _ in ctx.verified_facts],
                    unknown_questions=[],
                    warnings=["Generated via local Ollama; human review required."],
                    model_id=self.model,
                    prompt_version="ollama_v1",
                )
        except Exception:
            res = self._fallback.generate_draft(job, ctx)
            res.warnings.append("Ollama unavailable; fell back to deterministic template.")
            return res
