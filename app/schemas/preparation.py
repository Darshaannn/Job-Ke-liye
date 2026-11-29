from datetime import datetime
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field


class PackageStatus(StrEnum):
    PREPARING = "preparing"
    NEEDS_INPUT = "needs_input"
    READY_FOR_REVIEW = "ready_for_review"
    READY_FOR_MANUAL = "ready_for_manual"


class DraftResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    job_analysis: str = Field(default="", max_length=4000)
    candidate_suitability: str = Field(default="", max_length=4000)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    skill_gaps: list[str] = Field(default_factory=list)
    relevant_projects: list[str] = Field(default_factory=list)
    cover_letter: str = Field(min_length=1, max_length=6000)
    application_answers: dict[str, str] = Field(default_factory=dict)
    resume_suggestions: list[str] = Field(default_factory=list)
    interview_preparation: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    cited_fact_ids: list[int] = Field(default_factory=list)
    unknown_questions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    model_id: str = "deterministic_template_v1"
    prompt_version: str = "v2"


class ActionPackageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: int
    resume_text: str | None = Field(default=None, max_length=20000)
    cloud_consent: bool = False
    model: str = "openai/gpt-oss-120b"


class ActionPackageUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cover_letter: str = Field(min_length=1, max_length=4000)


class ActionPackageOut(BaseModel):
    id: int
    job_id: int
    candidate_revision: int
    package_revision: int
    status: PackageStatus
    payload_hash: str
    attachment_hash: str
    draft: DraftResult
    created_at: datetime


class ApprovalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payload_hash: str
    attachment_hash: str


class ApprovalOut(BaseModel):
    id: int
    package_id: int
    payload_hash: str
    attachment_hash: str
    candidate_revision: int
    policy_version: str
    nonce: str
    expires_at: datetime
