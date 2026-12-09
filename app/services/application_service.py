from datetime import UTC, datetime
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.application import ApplicationAttempt
from app.models.discovery import JobOccurrence
from app.models.matching import Job
from app.models.preparation import ActionPackage, Approval
from app.services import profile_service

SOURCE_CAPABILITIES: dict[str, str] = {
    "internshala": "MANUAL",
    "naukri": "MANUAL",
    "indeed": "MANUAL",
    "unstop": "MANUAL",
    "wellfound": "MANUAL",
    "workindia": "MANUAL",
    "linkedin": "MANUAL",
    "greenhouse": "ASSISTED",
    "lever": "ASSISTED",
    "ashby": "ASSISTED",
}

PERMITTED_DOMAINS: dict[str, tuple[str, ...]] = {
    "internshala": ("internshala.com",),
    "naukri": ("naukri.com",),
    "indeed": ("indeed.com", "in.indeed.com"),
    "unstop": ("unstop.com",),
    "wellfound": ("wellfound.com", "angel.co"),
    "workindia": ("workindia.in",),
    "linkedin": ("linkedin.com",),
    "greenhouse": ("greenhouse.io", "boards.greenhouse.io"),
    "lever": ("lever.co", "jobs.lever.co"),
    "ashby": ("ashbyhq.com", "jobs.ashbyhq.com"),
}


class ApplicationExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    package_id: int
    approval_nonce: str = Field(min_length=8, max_length=64)
    idempotency_key: str = Field(min_length=8, max_length=64)
    source_name: str | None = Field(default=None, max_length=64)
    manual_confirmed: bool = False


class ApplicationExecuteResult(BaseModel):
    attempt_id: int
    source_capability: str
    status: str
    proof_kind: str
    receipt_id: str | None = None
    detail: str = ""


def resolve_display_apply_url(urls: list[str | None]) -> str:
    """Return a single validated, supported apply_url or '' if blank/conflicting/unsupported."""
    distinct = list(dict.fromkeys((u or "").strip() for u in urls if (u or "").strip()))
    if len(distinct) != 1:
        return ""
    candidate = distinct[0]
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    host = parsed.hostname.lower()
    for domains in PERMITTED_DOMAINS.values():
        if any(host == d or host.endswith("." + d) for d in domains):
            return candidate
    return ""


def _resolve_job_source(db: Session, job: Job) -> tuple[str, str | None]:
    occs = db.scalars(
        select(JobOccurrence)
        .where(JobOccurrence.job_id == job.id)
        .order_by(JobOccurrence.id.asc())
    ).all()
    distinct_urls = list(dict.fromkeys((o.apply_url or "").strip() for o in occs if (o.apply_url or "").strip()))
    if len(distinct_urls) > 1:
        raise PermissionError("Multiple conflicting application URLs exist; explicit review required.")
    if not distinct_urls:
        return "unsupported", None
    apply_url = distinct_urls[0]
    parsed = urlparse(apply_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PermissionError("Invalid application destination URL.")
    host = parsed.hostname.lower()
    for source_key, domains in PERMITTED_DOMAINS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return source_key, apply_url
    return "unsupported", apply_url


def execute_application(db: Session, req: ApplicationExecuteRequest) -> ApplicationExecuteResult:
    controls = profile_service.get_controls(db)
    if req.source_name and req.source_name.lower() == "synthetic_demo":
        raise PermissionError("Synthetic demo execution is disabled in production.")

    existing = db.scalar(
        select(ApplicationAttempt).where(ApplicationAttempt.idempotency_key == req.idempotency_key)
    )
    if existing is not None:
        raise PermissionError("Duplicate idempotency_key; refusing to re-execute.")

    pkg = db.get(ActionPackage, req.package_id)
    if pkg is None:
        raise ValueError("ActionPackage not found.")

    job = db.scalar(select(Job).where(Job.id == pkg.job_id).with_for_update())
    if job is None:
        raise ValueError("Associated job not found.")
    if not req.manual_confirmed:
        if getattr(job, "is_archived", False) or getattr(job, "is_closed", False):
            raise PermissionError("Cannot execute application for archived or closed job.")
        if getattr(job, "verification_status", "") == "expired_closed":
            raise PermissionError("Cannot execute application for expired job.")
        deadline = getattr(job, "application_deadline", None)
        if deadline is not None:
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=UTC)
            if deadline < datetime.now(UTC):
                raise PermissionError("Cannot execute application: application deadline has passed.")

    from app.models.foundation import Profile
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    if not profile or profile.is_synthetic:
        raise PermissionError("Application execution blocked: candidate profile is unconfigured or synthetic.")
    if getattr(pkg, "candidate_revision", profile.revision) != profile.revision:
        raise PermissionError("Package is stale: candidate profile revision has changed.")
    from app.models.preparation import ResumeVersion
    active_resume = db.scalar(
        select(ResumeVersion)
        .where(ResumeVersion.owner_id == profile.owner_id, ResumeVersion.is_active == True)
        .order_by(ResumeVersion.id.desc())
    )
    if getattr(pkg, "resume_version_id", None) != (active_resume.id if active_resume else None):
        raise PermissionError("Package is stale: active résumé has changed. Re-prepare package.")

    prior_confirmed = db.scalar(
        select(ApplicationAttempt)
        .join(ActionPackage, ApplicationAttempt.package_id == ActionPackage.id)
        .where(
            ActionPackage.job_id == pkg.job_id,
            ApplicationAttempt.status.in_(["confirmed", "uncertain"]),
        )
    )
    if prior_confirmed is not None:
        raise PermissionError("Duplicate application blocked: job already has a confirmed or uncertain application.")

    resolved_source, _apply_url = _resolve_job_source(db, job)
    if req.source_name and req.source_name.strip().lower() != resolved_source:
        raise PermissionError(
            f"Client source '{req.source_name}' does not match stored job source '{resolved_source}'."
        )

    capability = SOURCE_CAPABILITIES.get(resolved_source, "UNSUPPORTED")
    if capability == "UNSUPPORTED":
        raise PermissionError(f"Source '{resolved_source}' is UNSUPPORTED; action required.")

    approval = db.scalar(
        select(Approval).where(
            Approval.nonce == req.approval_nonce,
            Approval.package_id == pkg.id,
            Approval.revoked == False,
        )
    )
    if approval is None:
        raise PermissionError("Invalid or revoked approval nonce.")
    if getattr(approval, "candidate_revision", profile.revision) != profile.revision:
        raise PermissionError("Approval is stale: candidate profile revision has changed.")
    exp = approval.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp < datetime.now(UTC):
        raise PermissionError("Approval expired.")
    if approval.payload_hash != pkg.payload_hash or approval.attachment_hash != pkg.attachment_hash:
        raise PermissionError("Package mutated after approval.")

    # Only consume approval when recording confirmation (not on read-only handoff)
    if req.manual_confirmed:
        approval.revoked = True
        status_val = "confirmed"
        proof = "user_reported"
    else:
        status_val = "handed_off"
        proof = "assisted_handoff" if capability == "ASSISTED" else "manual_handoff"

    attempt = ApplicationAttempt(
        package_id=pkg.id,
        idempotency_key=req.idempotency_key,
        source_name=resolved_source,
        source_capability=capability,
        status=status_val,
        proof_kind=proof,
        receipt_id=None,
    )
    db.add(attempt)
    profile_service.record_audit(db, "APP_HANDOFF", f"{proof} source={resolved_source} status={status_val}")
    db.flush()
    return ApplicationExecuteResult(
        attempt_id=attempt.id,
        source_capability=capability,
        status=status_val,
        proof_kind=proof,
    )
