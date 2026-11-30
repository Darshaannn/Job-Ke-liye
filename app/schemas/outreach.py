from datetime import datetime
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field


class OutreachChannel(StrEnum):
    LINKEDIN_MANUAL = "linkedin_manual"
    EMAIL_DRAFT = "email_draft"


class OutreachType(StrEnum):
    POST_APPLICATION = "post_application"
    SPECULATIVE = "speculative"


class CompanyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    official_domain: str | None = Field(default=None, max_length=200)
    careers_url: str | None = Field(default=None, max_length=500)
    verification_status: str = Field(default="unverified", pattern="^(unverified|verified)$")
    evidence_summary: str = Field(default="", max_length=2000)


class CompanyOut(BaseModel):
    id: int
    name: str
    official_domain: str | None
    careers_url: str | None
    verification_status: str
    evidence_summary: str
    description: str | None = None
    products_services: str | None = None
    industry: str | None = None
    locations: str | None = None
    technologies: str | None = None
    internship_opportunities: str | None = None
    last_researched_at: datetime | None = None
    created_at: datetime


class ContactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company_id: int
    full_name: str = Field(min_length=1, max_length=120)
    role_title: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=200)
    linkedin_url: str | None = Field(default=None, max_length=500)
    source_url: str | None = Field(default=None, max_length=500)
    is_verified_hiring_contact: bool = False


class ContactOut(BaseModel):
    id: int
    company_id: int
    full_name: str
    role_title: str
    email: str | None
    linkedin_url: str | None
    source_url: str | None
    is_verified_hiring_contact: bool
    opted_out: bool


class OutreachDraftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company_id: int
    contact_id: int | None = None
    job_id: int | None = None
    channel: OutreachChannel
    outreach_type: OutreachType = OutreachType.SPECULATIVE


class OutreachDraftOut(BaseModel):
    id: int
    company_id: int
    contact_id: int | None = None
    job_id: int | None = None
    channel: OutreachChannel
    outreach_type: OutreachType
    subject: str
    body_text: str
    follow_up_count: int
    status: str
    created_at: datetime

