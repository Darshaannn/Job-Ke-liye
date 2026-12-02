from datetime import datetime
from enum import StrEnum
from pydantic import BaseModel, Field


class EligibilityStatus(StrEnum):
    ELIGIBLE = "eligible"
    REVIEW = "review"
    EXCLUDED = "excluded"


class MatchExplanation(BaseModel):
    matched_fact_ids: list[int]
    matched_skills: list[str]
    gaps: list[str]
    unknowns: list[str]
    exclusion_reasons: list[str]
    evidence_snippets: list[str]
    dimension_scores: dict[str, float]
    tfidf_similarity: float
    reasons_to_apply: list[str] = []
    reasons_to_reconsider: list[str] = []
    disclaimer: str = "Heuristic fit score only; not an ATS guarantee or hiring probability."


class MatchOut(BaseModel):
    id: int
    job_id: int
    company_name: str
    job_title: str
    profile_revision: int
    eligibility_status: EligibilityStatus
    fit_score: float = Field(ge=0.0, le=100.0)
    ranker_version: str
    explanation: MatchExplanation
    candidate_decision: str | None = None
    decision_notes: str | None = None
    decided_at: datetime | None = None
    location_text: str = "unknown"
    remote_scope: str = "unknown"
    stipend_min: int | None = None
    stipend_currency: str | None = None
    stipend_period: str = "unknown"
    apply_url: str = ""
    original_posting_url: str = ""
    source_provider: str = ""
    source_board: str = ""
    external_job_id: str = ""
    description_text: str = ""
    verification_status: str | None = None
    source_evidence: str | None = None
    posted_at: datetime | None = None
    updated_at: datetime



class PaginatedMatchesOut(BaseModel):
    items: list[MatchOut]
    total: int
    page: int
    page_size: int
    total_pages: int
    counts: dict[str, int]
