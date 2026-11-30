from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class TargetRole(StrEnum):
    SDE = "sde"
    FULL_STACK = "full_stack"
    FRONTEND = "frontend"
    PYTHON_BACKEND = "python_backend"
    BACKEND = "backend"
    GENAI_LLM = "genai_llm"
    LLM_ENGINEERING = "llm_engineering"
    AI_ENGINEERING = "ai_engineering"
    AI_AUTOMATION = "ai_automation"
    ML = "ml"
    AI_RESEARCH = "ai_research"
    DATA_ANALYTICS = "data_analytics"
    DATA_SCIENCE = "data_science"
    DATA_ENGINEERING = "data_engineering"


class StipendPeriod(StrEnum):
    MONTHLY = "monthly"
    YEARLY = "yearly"
    HOURLY = "hourly"
    UNKNOWN = "unknown"


class LocationOption(StrEnum):
    MUMBAI_ONSITE = "mumbai_onsite"
    MUMBAI_HYBRID = "mumbai_hybrid"
    REMOTE_INDIA = "remote_india"
    INTERNATIONAL_REMOTE_INDIA_ELIGIBLE = "international_remote_india_eligible"


class FactSource(StrEnum):
    USER = "user"
    SYNTHETIC_SEED = "synthetic_seed"
    RESUME_IMPORT = "resume_import"


class FactStatus(StrEnum):
    VERIFIED = "verified"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


class ContactInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    city: str = Field(default="Mumbai", max_length=64)
    linkedin_url: str | None = Field(default=None, max_length=255)
    github_url: str | None = Field(default=None, max_length=255)
    portfolio_url: str | None = Field(default=None, max_length=255)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(min_length=1, max_length=120)
    contact: ContactInfo
    is_synthetic: bool = True


class ProfileOut(BaseModel):
    owner_id: str
    display_name: str
    contact: ContactInfo
    is_synthetic: bool
    revision: int
    updated_at: datetime


class PreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_roles: list[TargetRole] = Field(min_length=1)
    min_stipend_amount: int | None = Field(default=7000, ge=0)
    stipend_currency: str = Field(default="INR", pattern="^[A-Z]{3}$")
    stipend_period: StipendPeriod = StipendPeriod.MONTHLY
    flag_unknown_stipend: bool = True
    allowed_locations: list[LocationOption] = Field(min_length=1)
    daily_application_limit: int = Field(default=3, ge=1, le=20)
    internship_duration: str | None = Field(default="any", max_length=64)
    joining_availability: str | None = Field(default="immediate", max_length=64)
    posting_freshness_days: int | None = Field(default=30, ge=1, le=365)


class PreferenceOut(BaseModel):
    target_roles: list[TargetRole]
    min_stipend_amount: int | None
    stipend_currency: str
    stipend_period: StipendPeriod
    flag_unknown_stipend: bool
    allowed_locations: list[LocationOption]
    daily_application_limit: int
    internship_duration: str | None = "any"
    joining_availability: str | None = "immediate"
    posting_freshness_days: int | None = 30
    updated_at: datetime


class FactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field(min_length=1, max_length=64)
    fact_key: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=2000)
    source: FactSource = FactSource.USER
    status: FactStatus = FactStatus.VERIFIED


class FactOut(BaseModel):
    id: int
    category: str
    fact_key: str
    value: str
    source: FactSource
    status: FactStatus
    updated_at: datetime


class ControlStateOut(BaseModel):
    dry_run: bool
    discovery_enabled: bool
    outbound_kill_switch: bool


class ControlToggleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class ProfileReconfigureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(min_length=1, max_length=120)
    contact: ContactInfo
    facts: list[FactCreate] = Field(default_factory=list)
    replace_all_facts: bool = True

