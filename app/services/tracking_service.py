"""Tracking and Follow-Up Service.
Implements application lifecycle transitions with validation,
immutable status history auditing, and proactive follow-up reminder scheduling.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Sequence
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.matching import Job, Match
from app.models.outreach import Company
from app.models.tracking import (
    ApplicationRecord,
    ApplicationStatus,
    ApplicationStatusHistory,
    FollowUpReminder,
)
from app.models.events import PersistedEvent

logger = logging.getLogger("careerpilot.tracking")


VALID_STATUSES = {s.value for s in ApplicationStatus}


def get_or_create_application_record(
    db: Session,
    job_id: int,
    match_id: int | None = None,
    owner_id: str = "local_user",
) -> ApplicationRecord:
    rec = db.scalar(
        select(ApplicationRecord).where(
            ApplicationRecord.owner_id == owner_id,
            ApplicationRecord.job_id == job_id,
        )
    )
    if rec is None:
        rec = ApplicationRecord(
            owner_id=owner_id,
            job_id=job_id,
            match_id=match_id,
            candidate_decision="approved",
            status=ApplicationStatus.SHORTLISTED.value,
            preparation_status="none",
            outreach_status="none",
        )
        db.add(rec)
        db.flush()

        history = ApplicationStatusHistory(
            application_record_id=rec.id,
            from_status=None,
            to_status=rec.status,
            actor="user",
            reason="Initial shortlisting",
        )
        db.add(history)
        db.flush()

    return rec


def update_application_status(
    db: Session,
    record_id: int,
    to_status: str,
    notes: str | None = None,
    evidence: str | None = None,
    actor: str = "user",
) -> ApplicationRecord:
    rec = db.get(ApplicationRecord, record_id)
    if rec is None:
        raise ValueError("Application record not found")

    if to_status not in VALID_STATUSES:
        raise ValueError(f"Invalid application status '{to_status}'")

    # Anti-fabrication check: independently confirmed application requires actual evidence
    if to_status == ApplicationStatus.CONFIRMED_APPLICATION.value:
        if not evidence or not evidence.strip():
            raise ValueError(
                "Cannot mark 'Independently confirmed application' without verification evidence (e.g. ATS confirmation ID, email receipt)."
            )

    old_status = rec.status
    rec.status = to_status
    if notes is not None:
        rec.notes = notes
    if evidence is not None:
        rec.confirmation_evidence = evidence

    # Record timestamped audit history
    history = ApplicationStatusHistory(
        application_record_id=rec.id,
        from_status=old_status,
        to_status=to_status,
        actor=actor,
        reason=notes,
        evidence=evidence,
    )
    db.add(history)

    # Persist structured event
    job = db.get(Job, rec.job_id)
    company_name = job.company_name if job else "Unknown Company"
    db.add(
        PersistedEvent(
            event_type="APPLICATION_STATUS_UPDATED",
            summary=f"Application for {company_name} updated to {to_status}",
            source=company_name,
            outcome="success",
            sanitized_details=f"From: {old_status} -> To: {to_status}. Notes: {notes or 'None'}",
        )
    )

    # Automatically generate recommended follow-up reminder if status transitioned to an active application
    now = datetime.now(UTC)
    if to_status in {ApplicationStatus.APPLIED_USER_REPORTED.value, ApplicationStatus.CONFIRMED_APPLICATION.value}:
        company = db.scalar(select(Company).where(Company.name == company_name)) if job else None
        create_follow_up_reminder(
            db=db,
            application_record_id=rec.id,
            company_id=company.id if company else None,
            due_at=now + timedelta(days=5),
            reason=f"Send professional follow-up on internship application to {company_name}",
            owner_id=rec.owner_id,
        )

    db.flush()
    return rec


def create_follow_up_reminder(
    db: Session,
    due_at: datetime,
    reason: str,
    application_record_id: int | None = None,
    company_id: int | None = None,
    notes: str | None = None,
    owner_id: str = "local_user",
) -> FollowUpReminder:
    reminder = FollowUpReminder(
        owner_id=owner_id,
        application_record_id=application_record_id,
        company_id=company_id,
        due_at=due_at,
        reason=reason,
        status="pending",
        notes=notes,
    )
    db.add(reminder)
    db.flush()
    return reminder


def list_follow_up_reminders(
    db: Session,
    status: str | None = None,
    owner_id: str = "local_user",
) -> list[FollowUpReminder]:
    stmt = select(FollowUpReminder).where(FollowUpReminder.owner_id == owner_id)
    if status and status != "all":
        stmt = stmt.where(FollowUpReminder.status == status)
    stmt = stmt.order_by(FollowUpReminder.due_at.asc())
    return list(db.scalars(stmt).all())


def update_reminder_status(
    db: Session,
    reminder_id: int,
    status: str,
    notes: str | None = None,
) -> FollowUpReminder:
    if status not in {"pending", "completed", "dismissed"}:
        raise ValueError(f"Invalid reminder status '{status}'")
    rem = db.get(FollowUpReminder, reminder_id)
    if rem is None:
        raise ValueError("Reminder not found")
    rem.status = status
    if notes is not None:
        rem.notes = notes
    db.flush()
    return rem
