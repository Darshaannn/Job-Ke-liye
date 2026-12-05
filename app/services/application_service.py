from datetime import UTC, datetime
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.application import ApplicationAttempt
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


def _resolve_job_source(db: Session, job_id: int) -> str:
    job = db.get(Job, job_id)
    if job is None:
        raise ValueError("Associated job not found.")
    sp = (getattr(job, "source_platform", None) or "").strip().lower()
    if sp in SOURCE_CAPABILITIES:
        return sp
    for url_attr in ("apply_url", "posting_url", "source_url"):
        raw = getattr(job, url_attr, None) or ""
        host = (urlparse(raw).hostname or "").lower()
        for key in SOURCE_CAPABILITIES:
            if key in host:
                return key
    return sp or "unsupported"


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

    from app.models.foundation import Profile
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    if not profile or profile.is_synthetic:
        raise PermissionError("Application execution blocked: candidate profile is unconfigured or synthetic.")

    # Duplicate confirmed/uncertain application prevention across all packages for the same job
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

    resolved_source = _resolve_job_source(db, pkg.job_id)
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
    exp = approval.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp < datetime.now(UTC):
        raise PermissionError("Approval expired.")
    if approval.payload_hash != pkg.payload_hash or approval.attachment_hash != pkg.attachment_hash:
        raise PermissionError("Package mutated after approval.")

    # External writes are blocked by kill switch; read-only manual/assisted handoff is allowed
    is_external_write = False
    if is_external_write and controls.outbound_kill_switch:
        raise PermissionError("Outbound kill switch is active; execution blocked.")

    # Consume one-time nonce only after all validations pass
    approval.revoked = True

    if capability in {"MANUAL", "ASSISTED"}:
        if req.manual_confirmed:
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

    raise PermissionError(f"No automatic submission adapter for '{resolved_source}'.")
