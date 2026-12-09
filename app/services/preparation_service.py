import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.encryption import EncryptionService
from app.models.matching import Job
from app.models.foundation import SystemSetting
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
    Never receives phone, email, or secrets, and never dumps raw DB keys.
    """
    cited_ids = [fid for fid, _, _ in verified_facts]
    skills: list[str] = []
    projects: list[str] = []
    education: list[str] = []
    experience: list[str] = []
    portfolio: list[str] = []

    for _, key, val in verified_facts:
        k = key.lower()
        v = val.strip()
        if not v:
            continue
        if any(p in k for p in ("preference", "preferred_", "target_", "stipend", "availability")):
            continue
        if "skill" in k or "tech" in k or "language" in k:
            skills.append(v)
        elif "project" in k:
            projects.append(v)
        elif "edu" in k or "degree" in k or "college" in k or "university" in k:
            education.append(v)
        elif "exp" in k or "intern" in k or "work" in k:
            experience.append(v)
        elif "github" in k or "portfolio" in k or "linkedin" in k or "url" in k:
            portfolio.append(v)

    skills_text = ", ".join(skills[:5]) if skills else ""
    skills_para = (
        f"I bring practical experience in {skills_text}."
        if skills_text
        else "I am currently updating my verified technical skills for this role."
    )
    project_para = (
        f"\n\nIn particular, my work on {projects[0]} demonstrates my ability to build and ship solutions."
        if projects
        else ""
    )
    edu_clause = f"With a background in {education[0]}, " if education else ""
    exp_clause = f" Additionally, my experience with {experience[0]} has prepared me to contribute quickly in a team environment." if experience else ""
    portfolio_line = f"\n\nMy work is available for review at {portfolio[0]}." if portfolio else ""

    cover_letter = (
        f"Dear Hiring Team at {job.company_name},\n\n"
        f"I am writing to apply for the {job.title} internship at {job.company_name}. "
        f"{edu_clause}{skills_para}"
        f"{project_para}{exp_clause}{portfolio_line}\n\n"
        f"I would welcome the opportunity to discuss how I can contribute to {job.company_name}.\n\n"
        "Best regards,\nApplicant"
    )
    unknowns: list[str] = []
    if job.stipend_min is None:
        unknowns.append("Confirm stipend/compensation expectations")
    missing_info = list(unknowns)
    if not skills:
        missing_info.append("No verified technical skill facts found; add skills before applying.")
    if not projects:
        missing_info.append("No verified project facts found; add a project before applying.")

    return DraftResult(
        job_analysis=f"Offline deterministic analysis for {job.title} at {job.company_name} ({job.location_text}).",
        candidate_suitability=f"Match grounded in {len(verified_facts)} verified candidate facts.",
        required_skills=["Software Engineering", "Problem Solving"],
        preferred_skills=skills[:3],
        skill_gaps=[],
        relevant_projects=projects[:3],
        cover_letter=cover_letter,
        application_answers={
            f"Why are you interested in {job.company_name}?": (
                f"Interested in applying {skills_text} to {job.title} at {job.company_name}."
                if skills_text
                else f"Interested in the {job.title} role at {job.company_name}; verified skills pending review."
            ),
            "What relevant experience do you bring?": (
                f"Verified background in {skills_text}."
                if skills_text
                else "Verified experience details pending candidate review."
            ),
        },
        resume_suggestions=["Highlight verified projects matching the role description."],
        interview_preparation=[f"Review core fundamentals for {job.title}", "Prepare walkthrough of highlighted projects"],
        missing_information=missing_info,
        cited_fact_ids=cited_ids,
        unknown_questions=unknowns,
        warnings=["Prepared offline using deterministic template; human review required."],
        model_id="deterministic_template_v3",
        prompt_version="v3",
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
    backend_consent_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "cloud_ai_consent"))
    backend_consent = bool(backend_consent_row.value_bool) if backend_consent_row else False
    effective_consent = backend_consent and (cloud_consent or payload.cloud_consent)
    effective_model = model or payload.model
    if effective_consent and groq_key:
        draft = GroqAIProvider(api_key=groq_key, cloud_consent=True, model=effective_model).generate_draft(job, ctx)
    else:
        draft = TemplateAIProvider().generate_draft(job, ctx)
    status = PackageStatus.NEEDS_INPUT if draft.unknown_questions else PackageStatus.READY_FOR_REVIEW

    canonical_payload = draft.model_dump_json()
    payload_hash = _sha256(canonical_payload)
    from app.models.preparation import ResumeVersion
    active_resume = db.scalar(
        select(ResumeVersion)
        .where(ResumeVersion.owner_id == profile.owner_id, ResumeVersion.is_active == True)
        .order_by(ResumeVersion.id.desc())
    )
    attachment_hash = (
        active_resume.content_hash
        if active_resume and active_resume.content_hash
        else _sha256(payload.resume_text or "")
    )

    pkg = ActionPackage(
        owner_id=profile.owner_id,
        job_id=job.id,
        resume_version_id=active_resume.id if active_resume else None,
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
    from app.models.preparation import ResumeVersion
    active_resume = db.scalar(
        select(ResumeVersion)
        .where(ResumeVersion.owner_id == profile.owner_id, ResumeVersion.is_active == True)
        .order_by(ResumeVersion.id.desc())
    )
    if getattr(pkg, "resume_version_id", None) != (active_resume.id if active_resume else None):
        raise PermissionError("Active résumé has changed since package creation; re-prepare required.")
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
