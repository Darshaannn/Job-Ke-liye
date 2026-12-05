from datetime import UTC, datetime
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.application import ApplicationAttempt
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


def execute_application(db: Session, req: ApplicationExecuteRequest) -> ApplicationExecuteResult:
    controls = profile_service.get_controls(db)
    if controls.outbound_kill_switch:
        raise PermissionError("Outbound kill switch is active; execution blocked.")
    if req.source_name and req.source_name.lower() == "synthetic_demo":
        raise PermissionError("Synthetic demo execution is disabled in production.")

    existing = db.scalar(
        select(ApplicationAttempt).where(ApplicationAttempt.idempotency_key == req.idempotency_key)
    )
    if existing is not None:
        raise PermissionError("Duplicate idempotency_key; refusing to re-execute.")

    pkg = db.get(ActionPackage, req.package_id)
    if pkg is None:
        raise ValueError("ActionPackage not found")

    approval = db.scalar(
        select(Approval).where(
            Approval.package_id == pkg.id,
            Approval.nonce == req.approval_nonce,
        )
    )
    if approval is None or approval.revoked:
        raise PermissionError("Approval missing, revoked, or already consumed.")
    expires = approval.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires < datetime.now(UTC):
        raise PermissionError("Approval expired.")
    if approval.payload_hash != pkg.payload_hash or approval.attachment_hash != pkg.attachment_hash:
        raise PermissionError("Package mutated after approval.")

    # Consume one-time nonce
    approval.revoked = True

    source_key = (req.source_name or "manual").lower()
    capability = SOURCE_CAPABILITIES.get(source_key, "DISABLED")
    if capability == "DISABLED" or capability == "READ_ONLY":
        raise PermissionError(f"Source '{req.source_name}' has capability {capability}; write blocked.")

    if capability == "MANUAL":
        status_val = "confirmed" if req.manual_confirmed else "handed_off"
        proof = "user_reported" if req.manual_confirmed else "manual_handoff"
        attempt = ApplicationAttempt(
            package_id=pkg.id,
            idempotency_key=req.idempotency_key,
            source_name=req.source_name,
            source_capability=capability,
            status=status_val,
            proof_kind=proof,
            receipt_id=None,
        )
        db.add(attempt)
        profile_service.record_audit(db, "APP_MANUAL_HANDOFF", f"Manual handoff status={status_val}")
        db.flush()
        return ApplicationExecuteResult(
            attempt_id=attempt.id,
            source_capability=capability,
            status=status_val,
            proof_kind=proof,
        )

    # PERMITTED_WRITE (synthetic_demo)
    if controls.dry_run:
        attempt = ApplicationAttempt(
            package_id=pkg.id,
            idempotency_key=req.idempotency_key,
            source_name=req.source_name,
            source_capability=capability,
            status="dry_run_ok",
            proof_kind="dry_run",
            receipt_id=None,
            error_detail="DRY_RUN=true; simulated submission skipped",
        )
        db.add(attempt)
        db.flush()
        return ApplicationExecuteResult(
            attempt_id=attempt.id,
            source_capability=capability,
            status="dry_run_ok",
            proof_kind="dry_run",
            detail=attempt.error_detail,
        )

    receipt = f"demo-receipt-{pkg.id}"
    attempt = ApplicationAttempt(
        package_id=pkg.id,
        idempotency_key=req.idempotency_key,
        source_name=req.source_name,
        source_capability=capability,
        status="confirmed",
        proof_kind="synthetic_receipt",
        receipt_id=receipt,
    )
    db.add(attempt)
    profile_service.record_audit(db, "APP_DEMO_SUBMITTED", f"Simulated submission receipt={receipt}")
    db.flush()
    return ApplicationExecuteResult(
        attempt_id=attempt.id,
        source_capability=capability,
        status="confirmed",
        proof_kind="synthetic_receipt",
        receipt_id=receipt,
    )
