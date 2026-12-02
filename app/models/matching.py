from datetime import UTC, datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    canonical_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    company_name: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    employment_type: Mapped[str] = mapped_column(String(32), nullable=False, default="internship")
    location_text: Mapped[str] = mapped_column(String(120), nullable=False, default="unknown")
    remote_scope: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    work_arrangement: Mapped[str | None] = mapped_column(String(32), nullable=True, default="unknown")
    country_eligibility: Mapped[str | None] = mapped_column(String(64), nullable=True)
    internship_duration: Mapped[str | None] = mapped_column(String(64), nullable=True)
    joining_requirements: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_closed: Mapped[bool] = mapped_column(default=False, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stipend_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stipend_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stipend_currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    stipend_period: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    description_text: Mapped[str] = mapped_column(Text, nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_platform: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retrieval_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    application_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("owner_id", "job_id", name="uq_matches_owner_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str] = mapped_column(String(64), nullable=False, default="local_user")
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    profile_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    eligibility_status: Mapped[str] = mapped_column(String(16), nullable=False)
    fit_score: Mapped[float] = mapped_column(Float, nullable=False)
    ranker_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0.0")
    explanation_json: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)  # approved, rejected
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requires_revalidation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
