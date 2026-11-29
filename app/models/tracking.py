"""Application Lifecycle and Follow-Up Management models.
Enforces typed lifecycle states, timestamped transition histories,
and proactive follow-up reminder scheduling.
"""

from datetime import UTC, datetime
from enum import StrEnum
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ApplicationStatus(StrEnum):
    SHORTLISTED = "Shortlisted"
    PREPARING = "Preparing"
    READY_FOR_APPLICATION = "Ready for application"
    MANUAL_HANDOFF = "Manual handoff"
    APPLIED_USER_REPORTED = "Applied - user reported"
    CONFIRMED_APPLICATION = "Independently confirmed application"
    CONTACTED = "Contacted"
    RESPONSE_RECEIVED = "Response received"
    ASSESSMENT = "Assessment"
    INTERVIEW = "Interview"
    EMPLOYER_REJECTION = "Employer rejection"
    OFFER = "Offer"
    CLOSED = "Closed"


class ApplicationRecord(Base):
    """Normalized application lifecycle tracker record."""
    __tablename__ = "application_records"
    __table_args__ = (
        UniqueConstraint("owner_id", "job_id", name="uq_app_record_owner_job"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str] = mapped_column(String(64), nullable=False, default="local_user")
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id", ondelete="SET NULL"), nullable=True)

    candidate_decision: Mapped[str] = mapped_column(String(32), nullable=False, default="approved")
    status: Mapped[str] = mapped_column(String(64), nullable=False, default=ApplicationStatus.SHORTLISTED.value)
    preparation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    outreach_status: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    confirmation_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    history: Mapped[list["ApplicationStatusHistory"]] = relationship(
        back_populates="application_record", cascade="all, delete-orphan", order_by="ApplicationStatusHistory.id.asc()"
    )
    reminders: Mapped[list["FollowUpReminder"]] = relationship(
        back_populates="application_record", cascade="all, delete-orphan"
    )


class ApplicationStatusHistory(Base):
    """Immutable audit trail of application lifecycle status transitions."""
    __tablename__ = "application_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_record_id: Mapped[int] = mapped_column(
        ForeignKey("application_records.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_status: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="user")
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    application_record: Mapped["ApplicationRecord"] = relationship(back_populates="history")


class FollowUpReminder(Base):
    """Follow-up reminder records with due date, company, reason, and completion status."""
    __tablename__ = "follow_up_reminders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str] = mapped_column(String(64), nullable=False, default="local_user")
    application_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("application_records.id", ondelete="CASCADE"), nullable=True
    )
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=True
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending, completed, dismissed
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    application_record: Mapped["ApplicationRecord | None"] = relationship(back_populates="reminders")
