import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.encryption import EncryptionService
from app.models.matching import Job
from app.models.preparation import ActionPackage, Approval
from app.schemas.preparation import (
    ActionPackageCreate,
    ActionPackageOut,
    ApprovalCreate,
    ApprovalOut,
    DraftResult,
    PackageStatus,
)
from app.services import profile_service


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_offline_draft(
    job: Job,
    verified_facts: list[tuple[int, str, str]],
) -> DraftResult:
    """Deterministic offline template draft grounded strictly in verified fact IDs.
    Never receives phone, email, or secrets.
    """
    cited_ids = [fid for fid, _, _ in verified_facts]
    fact_lines = [f"- {key}: {val}" for _, key, val in verified_facts[:5]]
    summary_block = "\n".join(fact_lines) if fact_lines else "- (No verified facts provided yet)"

    cover_letter = (
        f"Application for {job.title} at {job.company_name}.\n\n"
        f"Verified background highlights:\n{summary_block}\n\n"
        "Please review all fields before manual submission."
    )
    unknowns: list[str] = []
    if job.stipend_min is None:
        unknowns.append("Confirm stipend/compensation expectations")

    return DraftResult(
        cover_letter=cover_letter,
        cited_fact_ids=cited_ids,
        unknown_questions=unknowns,
        warnings=["Prepared offline using deterministic template; human review required."],
    )


def create_action_package(
    db: Session,
    enc: EncryptionService,
    payload: ActionPackageCreate,
    cloud_consent: bool = False,
    model: str = "openai/gpt-oss-120b",
) -> ActionPackageOut:
    from app.core.config import get_settings
    from app.services.ai_provider import GroqAIProvider, SanitizedPromptContext, TemplateAIProvider

    job = db.get(Job, payload.job_id)
    if job is None:
        raise ValueError("Job not found")

    profile = profile_service.get_or_seed_profile(db, enc)
    if profile.is_synthetic:
        raise PermissionError(
            "Application preparation is blocked: candidate profile is currently synthetic or unconfigured. "
            "Please configure your genuine candidate profile and verified facts first."
        )

    all_facts = profile_service.list_facts(db, enc)
    verified = [(f.id, f.fact_key, f.value) for f in all_facts if f.status == "verified"]

    ctx = SanitizedPromptContext(
        job_title=job.title,
        company_name=job.company_name,
        verified_facts=verified,
    )
    groq_key = get_settings().groq_api_key
    effective_consent = cloud_consent or payload.cloud_consent
    effective_model = model or payload.model
    if effective_consent and groq_key:
        draft = GroqAIProvider(api_key=groq_key, cloud_consent=True, model=effective_model).generate_draft(job, ctx)
    else:
        draft = TemplateAIProvider().generate_draft(job, ctx)
    status = PackageStatus.NEEDS_INPUT if draft.unknown_questions else PackageStatus.READY_FOR_REVIEW

    canonical_payload = draft.model_dump_json()
    payload_hash = _sha256(canonical_payload)
    attachment_hash = _sha256(payload.resume_text or "")

    pkg = ActionPackage(
        owner_id=profile.owner_id,
        job_id=job.id,
        candidate_revision=profile.revision,
        package_revision=1,
        status=status.value,
        payload_json=canonical_payload,
        payload_hash=payload_hash,
        attachment_hash=attachment_hash,
    )
    db.add(pkg)
    profile_service.record_audit(db, "PACKAGE_CREATED", f"Created package for job_id={job.id}")
    db.flush()

    return ActionPackageOut(
        id=pkg.id,
        job_id=pkg.job_id,
        candidate_revision=pkg.candidate_revision,
        package_revision=pkg.package_revision,
        status=PackageStatus(pkg.status),
        payload_hash=pkg.payload_hash,
        attachment_hash=pkg.attachment_hash,
        draft=draft,
        created_at=pkg.created_at,
    )


def update_action_package_draft(
    db: Session,
    enc: EncryptionService,
    package_id: int,
    cover_letter: str,
) -> ActionPackageOut:
    """Save user edits to package, increment package_revision, and invalidate previous approvals."""
    pkg = db.get(ActionPackage, package_id)
    if pkg is None:
        raise ValueError("Package not found")

    # Invalidate all prior approvals
    prior_approvals = db.scalars(select(Approval).where(Approval.package_id == pkg.id)).all()
    for a in prior_approvals:
        a.revoked = True

    draft_dict = json.loads(pkg.payload_json)
    draft_dict["cover_letter"] = cover_letter
    draft_obj = DraftResult.model_validate(draft_dict)

    canonical_payload = draft_obj.model_dump_json()
    pkg.payload_json = canonical_payload
    pkg.payload_hash = _sha256(canonical_payload)
    pkg.package_revision += 1
    pkg.status = PackageStatus.READY_FOR_REVIEW.value

    profile_service.record_audit(db, "PACKAGE_EDITED", f"Updated package #{pkg.id} to rev {pkg.package_revision}")
    db.flush()

    return ActionPackageOut(
        id=pkg.id,
        job_id=pkg.job_id,
        candidate_revision=pkg.candidate_revision,
        package_revision=pkg.package_revision,
        status=PackageStatus(pkg.status),
        payload_hash=pkg.payload_hash,
        attachment_hash=pkg.attachment_hash,
        draft=draft_obj,
        created_at=pkg.created_at,
    )


def approve_package(
    db: Session,
    enc: EncryptionService,
    package_id: int,
    req: ApprovalCreate,
) -> ApprovalOut:
    pkg = db.get(ActionPackage, package_id)
    if pkg is None:
        raise ValueError("Package not found")

    profile = profile_service.get_or_seed_profile(db, enc)
    if pkg.candidate_revision != profile.revision:
        raise PermissionError("Candidate profile changed since package creation; re-prepare required.")
    if req.payload_hash != pkg.payload_hash or req.attachment_hash != pkg.attachment_hash:
        raise PermissionError("Package hash mismatch; approval invalidated.")

    # Invalidate any prior approvals for this package
    prior = db.scalars(select(Approval).where(Approval.package_id == pkg.id)).all()
    for a in prior:
        a.revoked = True

    approval = Approval(
        package_id=pkg.id,
        payload_hash=pkg.payload_hash,
        attachment_hash=pkg.attachment_hash,
        candidate_revision=pkg.candidate_revision,
        policy_version="v1",
        nonce=secrets.token_urlsafe(24),
        expires_at=datetime.now(UTC) + timedelta(hours=24),
        revoked=False,
    )
    pkg.status = PackageStatus.READY_FOR_MANUAL.value
    db.add(approval)
    profile_service.record_audit(db, "PACKAGE_APPROVED", f"Approved package_id={pkg.id} for manual handoff")
    db.flush()

    return ApprovalOut(
        id=approval.id,
        package_id=approval.package_id,
        payload_hash=approval.payload_hash,
        attachment_hash=approval.attachment_hash,
        candidate_revision=approval.candidate_revision,
        policy_version=approval.policy_version,
        nonce=approval.nonce,
        expires_at=approval.expires_at,
    )
