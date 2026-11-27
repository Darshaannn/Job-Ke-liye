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
    updated_at: datetime
