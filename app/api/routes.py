import hashlib
import json
from datetime import UTC, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import case, func, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.encryption import EncryptionService, OSKeyringAdapter
from app.core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    create_local_session,
    require_session,
    validate_host_and_origin,
)
from app.db.session import get_db
from app.models.events import PersistedEvent
from app.models.matching import Job, Match
from app.models.discovery import JobOccurrence, Source
from app.models.outreach import Company, Contact, OutreachDraft
from app.schemas.foundation import (
    ControlStateOut,
    ControlToggleIn,
    FactCreate,
    FactOut,
    PreferenceOut,
    PreferenceUpdate,
    ProfileOut,
    ProfileReconfigureRequest,
    ProfileUpdate,
)
from app.schemas.matching import EligibilityStatus, MatchExplanation, MatchOut, PaginatedMatchesOut
from app.schemas.outreach import (
    CompanyCreate,
    CompanyOut,
    ContactCreate,
    ContactOut,
    OutreachDraftCreate,
    OutreachDraftOut,
)
from app.schemas.preparation import (
    ActionPackageCreate,
    ActionPackageUpdate,
    ActionPackageOut,
    ApprovalCreate,
    ApprovalOut,
)
from app.services import (
    analytics_service,
    application_service,
    discovery_service,
    email_service,
    matching_service,
    outreach_service,
    preparation_service,
    profile_service,
    resume_parser,
)

health_router = APIRouter(tags=["health"])
api_router = APIRouter(prefix="/api/v1", tags=["v1"])


def get_encryption_service() -> EncryptionService:
    return EncryptionService(OSKeyringAdapter(), auto_provision=True)


@health_router.get("/health/live")
def health_live() -> dict[str, str]:
    return {"status": "ok"}


@health_router.get("/health/ready")
def health_ready(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    # Return database name securely without exposing host credentials
    res = db.execute(text("SELECT current_database()")).scalar()
    return {"status": "ready", "database": str(res or "")}


@api_router.post("/auth/session")
def issue_session(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    validate_host_and_origin(request, settings)
    session_id, csrf_token = create_local_session()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        samesite="lax",
        secure=False,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="strict",
        secure=False,
    )
    return {"csrf_token": csrf_token}


@api_router.get("/profile", response_model=ProfileOut)
def get_profile(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> ProfileOut:
    return profile_service.read_profile(db, enc)


@api_router.put("/profile", response_model=ProfileOut)
def put_profile(
    payload: ProfileUpdate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> ProfileOut:
    return profile_service.update_profile(db, enc, payload)


@api_router.post("/profile/reconfigure", response_model=ProfileOut)
def reconfigure_profile(
    payload: ProfileReconfigureRequest,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> ProfileOut:
    out = profile_service.reconfigure_candidate_profile(db, enc, payload)
    # Queue background rescore task to update match scores with new candidate profile
    try:
        discovery_service.enqueue_task(db, task_type="rescore_matches", payload_json="{}")
        db.commit()
    except Exception:
        pass
    return out




@api_router.get("/preferences", response_model=PreferenceOut)
def get_preferences(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> PreferenceOut:
    return profile_service.read_preferences(db, enc)


@api_router.put("/preferences", response_model=PreferenceOut)
def put_preferences(
    payload: PreferenceUpdate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> PreferenceOut:
    """Save preferences immediately and enqueue non-blocking background rescore task."""
    from app.models.discovery import Task

    out = profile_service.update_preferences(db, enc, payload)

    # Check if a rescore task is already queued; if not, enqueue one
    active_rescore = db.scalar(
        select(Task).where(
            Task.task_type == "rescore_matches",
            Task.status.in_(["pending", "running"]),
        )
    )
    if active_rescore is None:
        discovery_service.enqueue_task(db, task_type="rescore_matches", payload_json="{}")

    db.commit()
    return out


@api_router.get("/facts", response_model=list[FactOut])
def get_facts(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> list[FactOut]:
    return profile_service.list_facts(db, enc)


@api_router.post("/facts", response_model=FactOut, status_code=status.HTTP_201_CREATED)
def post_fact(
    payload: FactCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> FactOut:
    return profile_service.create_fact(db, enc, payload)


@api_router.delete("/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_fact(
    fact_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> None:
    deleted = profile_service.delete_fact(db, enc, fact_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Fact not found"},
        )


@api_router.get("/controls", response_model=ControlStateOut)
def get_controls(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> ControlStateOut:
    return profile_service.get_controls(db)


@api_router.post("/controls/discovery", response_model=ControlStateOut)
def toggle_discovery(
    payload: ControlToggleIn,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> ControlStateOut:
    return profile_service.set_control(db, "discovery_enabled", payload.enabled)


@api_router.post("/controls/kill-switch", response_model=ControlStateOut)
def toggle_kill_switch(
    payload: ControlToggleIn,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> ControlStateOut:
    return profile_service.set_control(db, "outbound_kill_switch", payload.enabled)


@api_router.get("/export")
def export_data(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> Response:
    payload = profile_service.export_local_data(db, enc)
    return Response(content=payload, media_type="application/json")


@api_router.delete("/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_data(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> None:
    profile_service.delete_local_data(db)


@api_router.post("/jobs/{job_id}/match", response_model=MatchOut)
def match_job(
    job_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> MatchOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Job not found"},
        )
    return matching_service.score_job_for_profile(db, enc, job)


@api_router.get("/jobs/{job_id}/match", response_model=MatchOut)
def get_job_match(
    job_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> MatchOut:
    row = db.scalar(select(Match).where(Match.job_id == job_id, Match.owner_id == "local_user"))
    job = db.get(Job, job_id)
    if row is None or job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Match not found"},
        )
    return MatchOut(
        id=row.id,
        job_id=row.job_id,
        company_name=job.company_name,
        job_title=job.title,
        profile_revision=row.profile_revision,
        eligibility_status=EligibilityStatus(row.eligibility_status),
        fit_score=row.fit_score,
        ranker_version=row.ranker_version,
        explanation=MatchExplanation.model_validate_json(row.explanation_json),
        updated_at=row.updated_at,
    )


@api_router.get("/matches", response_model=PaginatedMatchesOut)
def list_matches(
    eligibility: EligibilityStatus | None = Query(default=None),
    decision: str | None = Query(default=None),
    company: str | None = Query(default=None),
    source_name: str | None = Query(default=None),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="fit_score"),  # fit_score, posted_at, updated_at
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    include_closed: bool = Query(default=False),
    include_archived: bool = Query(default=False),
    include_test: bool = Query(default=False),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> PaginatedMatchesOut:
    from app.schemas.matching import PaginatedMatchesOut

    test_job_subquery = select(JobOccurrence.job_id).where(
        (JobOccurrence.external_job_id.in_(["e2e-intern-9001", "e2e-synthetic-9001"]))
        | (JobOccurrence.source_id.in_(select(Source.id).where(Source.name == "test_synthetic")))
    )

    base_filter = [
        Match.owner_id == "local_user",
    ]
    if not include_test:
        base_filter.append(Match.job_id.not_in(test_job_subquery))
    if not include_closed:
        base_filter.append(Job.is_closed == False)
    if not include_archived:
        base_filter.append(Job.is_archived == False)

    # Fast SQL filter counts for Job Inbox tabs (including approved and rejected)
    counts_query = (
        select(Match.eligibility_status, func.count(Match.id))
        .join(Job, Match.job_id == Job.id)
        .where(*base_filter)
        .group_by(Match.eligibility_status)
    )
    counts_raw = {r[0]: r[1] for r in db.execute(counts_query).all()}

    approved_count = db.scalar(
        select(func.count(Match.id))
        .join(Job, Match.job_id == Job.id)
        .where(*base_filter, Match.candidate_decision == "approved")
    ) or 0

    rejected_count = db.scalar(
        select(func.count(Match.id))
        .join(Job, Match.job_id == Job.id)
        .where(*base_filter, Match.candidate_decision == "rejected")
    ) or 0

    counts = {
        "eligible": counts_raw.get("eligible", 0),
        "review": counts_raw.get("review", 0),
        "excluded": counts_raw.get("excluded", 0),
        "approved": approved_count,
        "rejected": rejected_count,
        "total": sum(counts_raw.values()),
    }

    # Query construction
    query_filters = list(base_filter)
    if eligibility is not None:
        query_filters.append(Match.eligibility_status == eligibility.value)
    if decision is not None:
        if decision in {"none", "undecided"}:
            query_filters.append(Match.candidate_decision.is_(None))
        else:
            query_filters.append(Match.candidate_decision == decision)
    if company:
        query_filters.append(Job.company_name.ilike(f"%{company.strip()}%"))
    if search:
        search_term = f"%{search.strip()}%"
        query_filters.append(
            (Job.title.ilike(search_term)) | (Job.company_name.ilike(search_term)) | (Job.location_text.ilike(search_term))
        )

    # Subquery for 1:1 job occurrence mapping to eliminate duplication in joins
    occ_sub = (
        select(
            JobOccurrence.job_id,
            case((func.count(func.distinct(JobOccurrence.apply_url)) == 1, func.min(JobOccurrence.apply_url)), else_="").label("apply_url"),
            func.min(JobOccurrence.original_posting_url).label("original_posting_url"),
            func.min(JobOccurrence.external_job_id).label("external_job_id"),
            func.min(Source.name).label("source_name"),
            func.min(Source.board_identifier).label("board_identifier"),
        )
        .outerjoin(Source, JobOccurrence.source_id == Source.id)
        .group_by(JobOccurrence.job_id)
        .subquery()
    )

    if source_name:
        query_filters.append(occ_sub.c.source_name.ilike(f"%{source_name.strip()}%"))

    # Count matching items distinctly
    count_stmt = (
        select(func.count(Match.id))
        .join(Job, Match.job_id == Job.id)
        .outerjoin(occ_sub, occ_sub.c.job_id == Job.id)
        .where(*query_filters)
    )
    total_matching = db.scalar(count_stmt) or 0
    total_pages = max(1, (total_matching + page_size - 1) // page_size)

    # Main paginated query
    stmt = (
        select(
            Match,
            Job,
            occ_sub.c.apply_url,
            occ_sub.c.original_posting_url,
            occ_sub.c.external_job_id,
            occ_sub.c.source_name,
            occ_sub.c.board_identifier,
        )
        .join(Job, Match.job_id == Job.id)
        .outerjoin(occ_sub, occ_sub.c.job_id == Job.id)
        .where(*query_filters)
    )

    # Sorting
    order_col: Any
    if sort_by == "posted_at":
        order_col = Job.posted_at.desc() if sort_dir == "desc" else Job.posted_at.asc()
    elif sort_by == "updated_at":
        order_col = Match.updated_at.desc() if sort_dir == "desc" else Match.updated_at.asc()
    else:
        order_col = Match.fit_score.desc() if sort_dir == "desc" else Match.fit_score.asc()

    stmt = stmt.order_by(order_col, Match.id.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    from app.services.application_service import resolve_display_apply_url
    rows_all = db.execute(stmt).all()
    job_ids_page = [job.id for _, job, *_ in rows_all]
    urls_by_job: dict[int, list[str | None]] = {}
    if job_ids_page:
        for jid, u in db.execute(select(JobOccurrence.job_id, JobOccurrence.apply_url).where(JobOccurrence.job_id.in_(job_ids_page))).all():
            urls_by_job.setdefault(jid, []).append(u)

    items: list[MatchOut] = []
    for row, job, apply_url, orig_url, ext_id, src_name, board_id in rows_all:
        apply_url = resolve_display_apply_url(urls_by_job.get(job.id, []))
        items.append(
            MatchOut(
                id=row.id,
                job_id=row.job_id,
                company_name=job.company_name,
                job_title=job.title,
                profile_revision=row.profile_revision,
                eligibility_status=EligibilityStatus(row.eligibility_status),
                fit_score=row.fit_score,
                ranker_version=row.ranker_version,
                explanation=MatchExplanation.model_validate_json(row.explanation_json),
                candidate_decision=row.candidate_decision,
                decision_notes=row.decision_notes,
                decided_at=row.decided_at,
                location_text=job.location_text,
                remote_scope=job.remote_scope,
                stipend_min=job.stipend_min,
                stipend_currency=job.stipend_currency,
                stipend_period=job.stipend_period,
                apply_url=apply_url or "",
                original_posting_url=orig_url or apply_url or "",
                source_provider=src_name or "",
                source_board=board_id or "",
                external_job_id=ext_id or "",
                description_text=job.description_text or "",
                verification_status=job.verification_status,
                source_evidence=job.source_evidence,
                posted_at=job.posted_at,
                updated_at=row.updated_at,
            )
        )


    return PaginatedMatchesOut(
        items=items,
        total=total_matching,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        counts=counts,
    )


@api_router.get("/matches/diagnostics")
def get_match_diagnostics(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return diagnostic tally of why discovered internships are excluded or require review.
    Excludes test provenance. Clearly notes that counts may overlap across vacancies.
    """
    from collections import Counter
    from app.models.matching import Job, Match

    test_job_subquery = select(JobOccurrence.job_id).where(
        (JobOccurrence.external_job_id.in_(["e2e-intern-9001", "e2e-synthetic-9001"]))
        | (JobOccurrence.source_id.in_(select(Source.id).where(Source.name == "test_synthetic")))
    )

    stmt = (
        select(Match.explanation_json, Match.eligibility_status)
        .join(Job, Match.job_id == Job.id)
        .where(
            Job.employment_type == "internship",
            Job.is_archived == False,
            Job.is_closed == False,
            Match.owner_id == "local_user",
            Job.id.not_in(test_job_subquery),
        )
    )

    categories: Counter[str] = Counter()
    total_internships = 0
    eligible_count = 0
    review_count = 0
    excluded_count = 0

    for expl_json, elig in db.execute(stmt):
        total_internships += 1
        if elig == "eligible":
            eligible_count += 1
        elif elig == "review":
            review_count += 1
        else:
            excluded_count += 1

        try:
            d = json.loads(expl_json)
            reasons = d.get("exclusion_reasons", [])
            unknowns = d.get("unknowns", [])
            for r in reasons:
                r_lower = r.lower()
                if "outside india" in r_lower or "location" in r_lower:
                    categories["Outside preferred location / outside India"] += 1
                elif "senior" in r_lower or "full-time" in r_lower or "non-internship" in r_lower:
                    categories["Role type mismatch (senior/full-time role)"] += 1
                elif "domain" in r_lower or "unrelated" in r_lower:
                    categories["Unrelated technical domain"] += 1
                elif "stipend" in r_lower:
                    categories["Stipend below minimum threshold"] += 1
                elif "freshness" in r_lower or "age" in r_lower:
                    categories["Posting age exceeds freshness preference"] += 1
                else:
                    categories[f"Other exclusion: {r[:45]}"] += 1

            for u in unknowns:
                u_lower = u.lower()
                if "stipend" in u_lower:
                    categories["Stipend amount/currency unknown or unverified"] += 1
                elif "country eligibility" in u_lower or "apac" in u_lower or "unverified" in u_lower:
                    categories["India remote eligibility unconfirmed (Needs Review)"] += 1
                elif "domain" in u_lower:
                    categories["Target role match unconfirmed (Needs Review)"] += 1
                else:
                    categories[f"Other review factor: {u[:45]}"] += 1
        except Exception:
            pass

    return {
        "total_internships": total_internships,
        "eligible": eligible_count,
        "review": review_count,
        "excluded": excluded_count,
        "breakdown": [
            {"reason": reason, "count": count}
            for reason, count in categories.most_common()
        ],
        "note": "A vacancy may match multiple criteria; category totals may overlap.",
    }


@api_router.get("/jobs/{job_id}/details")
def get_job_details(
    job_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Retrieve full description and metadata on demand when candidate opens details."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    from app.services.application_service import resolve_display_apply_url
    occ_urls = db.scalars(select(JobOccurrence.apply_url).where(JobOccurrence.job_id == job.id)).all()
    occ = resolve_display_apply_url(list(occ_urls))
    return {
        "id": job.id,
        "company_name": job.company_name,
        "title": job.title,
        "employment_type": job.employment_type,
        "location_text": job.location_text,
        "remote_scope": job.remote_scope,
        "stipend_min": job.stipend_min,
        "stipend_max": job.stipend_max,
        "stipend_currency": job.stipend_currency,
        "stipend_period": job.stipend_period,
        "description_text": job.description_text,
        "apply_url": occ or "",
        "posted_at": job.posted_at.isoformat() if job.posted_at else None,
    }


@api_router.get("/dashboard/summary")
def dashboard_summary(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.discovery import Source
    from app.models.matching import Job
    from app.models.preparation import ActionPackage
    from app.models.application import ApplicationAttempt
    from app.models.tracking import ApplicationRecord, FollowUpReminder

    # Exclude synthetic test provenance from real dashboard matches and statistics
    test_job_subquery = select(JobOccurrence.job_id).where(
        (JobOccurrence.external_job_id.in_(["e2e-intern-9001", "e2e-synthetic-9001"]))
        | (JobOccurrence.source_id.in_(select(Source.id).where(Source.name == "test_synthetic")))
    )

    counts_rows = db.execute(
        select(Match.eligibility_status, func.count(Match.id))
        .join(Job, Match.job_id == Job.id)
        .where(
            Match.owner_id == "local_user",
            Match.job_id.not_in(test_job_subquery),
            Job.is_archived == False,
            Job.is_closed == False,
        )
        .group_by(Match.eligibility_status)
    ).all()
    counts = {status_val: cnt for status_val, cnt in counts_rows}

    # Enhanced operational metrics excluding test provenance and archived legacy ATS records
    companies_scanned = db.scalar(
        select(func.count(Source.id)).where(
            Source.last_success_at.is_not(None),
            Source.name != "test_synthetic",
            Source.is_archived == False,
        )
    ) or 0
    internships_count = db.scalar(
        select(func.count(Job.id)).where(
            Job.employment_type == "internship",
            Job.id.not_in(test_job_subquery),
            Job.is_archived == False,
            Job.is_closed == False,
        )
    ) or 0
    approved_count = db.scalar(
        select(func.count(Match.id)).where(
            Match.candidate_decision == "approved",
            Match.job_id.not_in(test_job_subquery),
        )
    ) or 0
    packages_count = db.scalar(
        select(func.count(ActionPackage.id)).where(
            ActionPackage.job_id.not_in(test_job_subquery)
        )
    ) or 0
    user_reported_apps = db.scalar(
        select(func.count(ApplicationRecord.id)).where(
            ApplicationRecord.status == "Applied - user reported",
            ApplicationRecord.job_id.not_in(test_job_subquery),
        )
    ) or 0
    confirmed_apps = db.scalar(
        select(func.count(ApplicationRecord.id)).where(
            ApplicationRecord.status == "Independently confirmed application",
            ApplicationRecord.job_id.not_in(test_job_subquery),
        )
    ) or 0
    interviews_count = db.scalar(
        select(func.count(ApplicationRecord.id)).where(
            ApplicationRecord.status == "Interview",
            ApplicationRecord.job_id.not_in(test_job_subquery),
        )
    ) or 0
    responses_count = db.scalar(
        select(func.count(ApplicationRecord.id)).where(
            ApplicationRecord.status.in_(["Response received", "Assessment", "Interview", "Offer"]),
            ApplicationRecord.job_id.not_in(test_job_subquery),
        )
    ) or 0
    upcoming_followups = db.scalar(
        select(func.count(FollowUpReminder.id)).where(
            FollowUpReminder.status == "pending",
        )
    ) or 0

    latest_event_id = db.scalar(select(func.max(PersistedEvent.id))) or 0
    controls = profile_service.get_controls(db)
    return {
        "counts": {
            "eligible": counts.get("eligible", 0),
            "review": counts.get("review", 0),
            "excluded": counts.get("excluded", 0),
            "companies_scanned": companies_scanned,
            "internships": internships_count,
            "approved": approved_count,
            "packages_prepared": packages_count,
            "submitted": user_reported_apps + confirmed_apps,
            "user_reported_applications": user_reported_apps,
            "confirmed_applications": confirmed_apps,
            "responses": responses_count,
            "interviews": interviews_count,
            "upcoming_followups": upcoming_followups,
        },
        "controls": controls.model_dump(),
        "latest_event_id": latest_event_id,
    }


@api_router.get("/events")
def stream_events(
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    since_id = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0
    events = db.scalars(
        select(PersistedEvent)
        .where(PersistedEvent.id > since_id)
        .order_by(PersistedEvent.id.asc())
        .limit(50)
    ).all()

    def event_generator():
        for ev in events:
            payload = json.dumps(
                {
                    "id": ev.id,
                    "event_type": ev.event_type,
                    "summary": ev.summary,
                    "created_at": ev.created_at.isoformat(),
                }
            )
            yield f"id: {ev.id}\nevent: {ev.event_type}\ndata: {payload}\n\n"
        yield ": heartbeat\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@api_router.post("/packages", response_model=ActionPackageOut, status_code=status.HTTP_201_CREATED)
def create_package(
    payload: ActionPackageCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> ActionPackageOut:
    try:
        return preparation_service.create_action_package(
            db, enc, payload, cloud_consent=payload.cloud_consent, model=payload.model
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PROFILE_SYNTHETIC_BLOCKED", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc


@api_router.get("/packages", response_model=list[dict[str, object]])
def list_action_packages(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from app.models.preparation import ActionPackage, Approval
    from app.models.matching import Job

    stmt = (
        select(ActionPackage, Job, Approval.nonce)
        .join(Job, ActionPackage.job_id == Job.id)
        .outerjoin(Approval, (Approval.package_id == ActionPackage.id) & (Approval.revoked.is_(False)))
        .order_by(ActionPackage.id.desc())
    )
    results = []
    for pkg, job, nonce in db.execute(stmt).all():
        draft_dict = json.loads(pkg.payload_json) if pkg.payload_json else {}
        results.append(
            {
                "id": pkg.id,
                "job_id": pkg.job_id,
                "company_name": job.company_name,
                "job_title": job.title,
                "candidate_revision": pkg.candidate_revision,
                "package_revision": pkg.package_revision,
                "status": pkg.status,
                "payload_hash": pkg.payload_hash,
                "attachment_hash": pkg.attachment_hash,
                "draft": draft_dict,
                "approval_nonce": nonce,
                "created_at": pkg.created_at.isoformat() if pkg.created_at else None,
            }
        )
    return results


@api_router.put("/packages/{package_id}", response_model=ActionPackageOut)
def update_action_package(
    package_id: int,
    payload: ActionPackageUpdate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> ActionPackageOut:
    try:
        return preparation_service.update_action_package_draft(
            db, enc, package_id, payload.cover_letter
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc


@api_router.post("/packages/{package_id}/approve", response_model=ApprovalOut)
def approve_action_package(
    package_id: int,
    payload: ApprovalCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> ApprovalOut:
    try:
        return preparation_service.approve_package(db, enc, package_id, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "APPROVAL_INVALIDATED", "message": str(exc)},
        ) from exc


@api_router.get("/companies", response_model=list[CompanyOut])
def list_companies(
    include_legacy: bool = Query(default=False),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[CompanyOut]:
    if include_legacy:
        companies = db.scalars(select(Company).order_by(Company.name.asc())).all()
    else:
        active_company_names = set(
            db.scalars(select(Job.company_name).where(Job.is_archived == False)).all()
        )
        outreach_company_ids = set(
            db.scalars(select(OutreachDraft.company_id)).all()
        )
        companies = [
            c
            for c in db.scalars(select(Company).order_by(Company.name.asc())).all()
            if c.name in active_company_names or c.id in outreach_company_ids
        ]
    return [
        CompanyOut(
            id=c.id,
            name=c.name,
            official_domain=c.official_domain,
            careers_url=c.careers_url,
            verification_status=c.verification_status,
            evidence_summary=c.evidence_summary,
            description=c.description,
            products_services=c.products_services,
            industry=c.industry,
            locations=c.locations,
            technologies=c.technologies,
            internship_opportunities=c.internship_opportunities,
            last_researched_at=c.last_researched_at,
            created_at=c.created_at,
        )
        for c in companies
    ]


@api_router.post("/companies", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> CompanyOut:
    return outreach_service.create_company(db, payload)


@api_router.post("/companies/{company_id}/research", response_model=CompanyOut)
def research_company(
    company_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CompanyOut:
    try:
        return outreach_service.research_company_evidence(db, company_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Company not found") from exc


@api_router.get("/contacts", response_model=list[ContactOut])
def list_contacts(
    company_id: int | None = Query(default=None),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[ContactOut]:
    stmt = select(Contact)
    if company_id is not None:
        stmt = stmt.where(Contact.company_id == company_id)
    stmt = stmt.order_by(Contact.id.asc())
    contacts = db.scalars(stmt).all()
    return [
        ContactOut(
            id=c.id,
            company_id=c.company_id,
            full_name=c.full_name,
            role_title=c.role_title,
            email=c.email,
            linkedin_url=c.linkedin_url,
            source_url=c.source_url,
            is_verified_hiring_contact=c.is_verified_hiring_contact,
            opted_out=c.opted_out,
        )
        for c in contacts
    ]


@api_router.post("/contacts", response_model=ContactOut, status_code=status.HTTP_201_CREATED)
def create_contact(
    payload: ContactCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> ContactOut:
    try:
        return outreach_service.create_contact(db, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc


@api_router.get("/outreach-drafts", response_model=list[OutreachDraftOut])
def list_outreach_drafts(
    company_id: int | None = Query(default=None),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[OutreachDraftOut]:
    stmt = select(OutreachDraft)
    if company_id is not None:
        stmt = stmt.where(OutreachDraft.company_id == company_id)
    stmt = stmt.order_by(OutreachDraft.id.desc())
    drafts = db.scalars(stmt).all()
    return [
        OutreachDraftOut(
            id=d.id,
            company_id=d.company_id,
            contact_id=d.contact_id,
            job_id=d.job_id,
            channel=outreach_service.OutreachChannel(d.channel),
            outreach_type=outreach_service.OutreachType(d.outreach_type),
            subject=d.subject,
            body_text=d.body_text,
            follow_up_count=d.follow_up_count,
            status=d.status,
            created_at=d.created_at,
        )
        for d in drafts
    ]


@api_router.put("/outreach-drafts/{draft_id}", response_model=OutreachDraftOut)
def update_outreach_draft(
    draft_id: int,
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> OutreachDraftOut:
    draft = db.get(OutreachDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    if "subject" in payload:
        draft.subject = payload["subject"]
    if "body_text" in payload:
        draft.body_text = payload["body_text"]
    if "status" in payload:
        draft.status = payload["status"]
    db.flush()
    return OutreachDraftOut(
        id=draft.id,
        company_id=draft.company_id,
        contact_id=draft.contact_id,
        job_id=draft.job_id,
        channel=outreach_service.OutreachChannel(draft.channel),
        outreach_type=outreach_service.OutreachType(draft.outreach_type),
        subject=draft.subject,
        body_text=draft.body_text,
        follow_up_count=draft.follow_up_count,
        status=draft.status,
        created_at=draft.created_at,
    )


@api_router.post("/contacts/{contact_id}/opt-out", response_model=ContactOut)
def opt_out_contact(
    contact_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> ContactOut:
    try:
        return outreach_service.opt_out_contact(db, contact_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc


@api_router.post("/outreach/drafts", response_model=OutreachDraftOut, status_code=status.HTTP_201_CREATED)
def create_outreach_draft(
    payload: OutreachDraftCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> OutreachDraftOut:
    try:
        return outreach_service.create_outreach_draft(db, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "OUTREACH_BLOCKED", "message": str(exc)},
        ) from exc


@api_router.post("/email/approve")
def approve_email_send(
    payload: email_service.EmailApprovalRequest,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        return email_service.create_email_approval(db, payload.draft_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "APPROVAL_BLOCKED", "message": str(exc)},
        ) from exc


@api_router.post("/email/send", response_model=email_service.EmailSendResult)
def send_email(
    payload: email_service.EmailSendRequest,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> email_service.EmailSendResult:
    # Resolve real transport: GmailTransport if OAuth connection token exists
    conn = db.scalar(
        select(email_service.OAuthConnection)
        .where(email_service.OAuthConnection.provider == "gmail", email_service.OAuthConnection.revoked == False)
        .order_by(email_service.OAuthConnection.id.desc())
    )
    access_token = None
    if conn and conn.encrypted_tokens:
        scopes_str = getattr(conn, "scopes", "") or ""
        if "gmail.send" not in scopes_str and not profile_service.get_controls(db).dry_run:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "GMAIL_SEND_SCOPE_REQUIRED", "message": "Reconnect Gmail with gmail.send permission."},
            )
        try:
            access_token = email_service.get_valid_gmail_access_token(db, required_scope="gmail.send")
        except Exception as exc:
            if not profile_service.get_controls(db).dry_run:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={"code": "GMAIL_RECONNECT_REQUIRED", "message": f"Gmail credential error: {exc}"},
                ) from exc

    transport = email_service.GmailTransport(access_token=access_token)
    try:
        return email_service.send_outreach_email(db, payload, transport)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "EMAIL_BLOCKED", "message": str(exc)},
        ) from exc


@api_router.post("/email/parse", response_model=email_service.InboundEmailClassification)
def parse_inbound_email(
    payload: email_service.InboundEmailParseRequest,
    _session: str = Depends(require_session),
) -> email_service.InboundEmailClassification:
    return email_service.classify_inbound_email(payload)


@api_router.get("/oauth/gmail/status")
def get_gmail_oauth_status(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return email_service.get_gmail_status(db)


@api_router.post("/oauth/gmail/start")
def start_gmail_oauth(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    try:
        return email_service.initiate_gmail_oauth(db, session_id=_session)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "OAUTH_CONFIG_REQUIRED", "message": str(exc)},
        ) from exc


@api_router.get("/oauth/gmail/callback")
def gmail_oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str = Query(default=""),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "OAUTH_DENIED", "message": f"Google authorization cancelled or denied: {error}"},
        )
    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "OAUTH_INVALID_REQUEST", "message": "Missing authorization code or state."},
        )
    try:
        session_cookie = request.cookies.get("cp_session")
        res = email_service.exchange_gmail_code(db, code, state, session_id=session_cookie)
        db.commit()
        return res
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "OAUTH_EXCHANGE_FAILED", "message": str(exc)},
        ) from exc


@api_router.post("/oauth/gmail/revoke")
def revoke_gmail_oauth(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    res = email_service.revoke_gmail_connection(db)
    db.commit()
    return res



@api_router.post("/email/alerts/ingest")
def ingest_email_job_alert(
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, object]:
    """Parse a job alert email (multi-listing) and ingest normalized vacancies into discovery & matching pipeline."""
    from app.services.alert_parser import parse_job_alert_email_multi
    from app.services import matching_service

    subject = payload.get("subject", "")
    body = payload.get("body", "")
    sender = payload.get("sender", "")
    platform_hint = payload.get("platform_id") or None

    vacancies = parse_job_alert_email_multi(
        subject=subject,
        body_text=body,
        sender=sender,
        platform_hint=platform_hint,
    )
    if not vacancies:
        return {"status": "skipped", "reason": "No relevant job alert listings detected", "ingested_count": 0}

    ingested_ids: list[int] = []
    for v in vacancies:
        rec = discovery_service.convert_parsed_vacancy_to_normalized_record(v)
        if rec is None:
            continue
        job, _is_new = discovery_service.ingest_normalized_job(
            db, rec, source_platform=v.source_platform, retrieval_method="manual_alert_import"
        )
        matching_service.score_job_for_profile(db, enc, job)
        ingested_ids.append(job.id)

    db.commit()
    return {
        "status": "ingested",
        "ingested_count": len(ingested_ids),
        "job_ids": ingested_ids,
    }


@api_router.post("/applications/execute", response_model=application_service.ApplicationExecuteResult)
def execute_application(
    payload: application_service.ApplicationExecuteRequest,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> application_service.ApplicationExecuteResult:
    try:
        return application_service.execute_application(db, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "EXECUTION_BLOCKED", "message": str(exc)},
        ) from exc


@api_router.get("/applications/history", response_model=list[dict[str, object]])
def list_application_history(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from app.models.application import ApplicationAttempt
    from app.models.preparation import ActionPackage
    from app.models.matching import Job

    stmt = (
        select(ApplicationAttempt, ActionPackage, Job)
        .join(ActionPackage, ApplicationAttempt.package_id == ActionPackage.id)
        .join(Job, ActionPackage.job_id == Job.id)
        .order_by(ApplicationAttempt.id.desc())
    )
    results = []
    for att, pkg, job in db.execute(stmt).all():
        results.append(
            {
                "id": att.id,
                "package_id": att.package_id,
                "company_name": job.company_name,
                "job_title": job.title,
                "source_name": att.source_name,
                "status": att.status,
                "proof_kind": att.proof_kind,
                "receipt_id": att.receipt_id,
                "created_at": att.created_at.isoformat() if att.created_at else None,
            }
        )
    return results


@api_router.get("/tracker/items", response_model=list[dict[str, object]])
def list_tracker_items(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """Return consolidated tracker items backed by ApplicationRecord and status history."""
    from app.models.preparation import ActionPackage
    from app.models.application import ApplicationAttempt
    from app.models.outreach import OutreachDraft, Company
    from app.models.tracking import ApplicationRecord, ApplicationStatusHistory, ApplicationStatus
    from app.services import tracking_service

    # Fetch all approved matches
    approved_matches = db.execute(
        select(Match, Job)
        .join(Job, Match.job_id == Job.id)
        .where(Match.candidate_decision == "approved")
        .order_by(Match.decided_at.desc().nullslast())
    ).all()

    items = []
    for match, job in approved_matches:
        # Get or create proper ApplicationRecord
        rec = tracking_service.get_or_create_application_record(db, job_id=job.id, match_id=match.id)

        # Check if package exists
        pkg = db.scalar(
            select(ActionPackage).where(ActionPackage.job_id == job.id).order_by(ActionPackage.id.desc()).limit(1)
        )
        if pkg and rec.preparation_status == "none":
            rec.preparation_status = pkg.status

        # Check company outreach
        comp = db.scalar(select(Company).where(Company.name == job.company_name).limit(1))
        outreach = None
        if comp:
            outreach = db.scalar(select(OutreachDraft).where(OutreachDraft.company_id == comp.id).order_by(OutreachDraft.id.desc()).limit(1))
            if outreach:
                rec.outreach_status = outreach.status

        db.flush()

        # Fetch status history
        histories = db.scalars(
            select(ApplicationStatusHistory)
            .where(ApplicationStatusHistory.application_record_id == rec.id)
            .order_by(ApplicationStatusHistory.created_at.asc())
        ).all()

        items.append(
            {
                "id": rec.id,
                "match_id": match.id,
                "job_id": job.id,
                "company_name": job.company_name,
                "job_title": job.title,
                "status": rec.status,
                "standard_status": rec.status,
                "candidate_decision": rec.candidate_decision,
                "preparation_status": rec.preparation_status,
                "outreach_status": rec.outreach_status,
                "confirmation_evidence": rec.confirmation_evidence or "",
                "notes": rec.notes or "",
                "package_id": pkg.id if pkg else None,
                "decided_at": match.decided_at.isoformat() if match.decided_at else None,
                "updated_at": rec.updated_at.isoformat() if rec.updated_at else None,
                "history": [
                    {
                        "id": h.id,
                        "from_status": h.from_status,
                        "to_status": h.to_status,
                        "actor": h.actor,
                        "reason": h.reason,
                        "evidence": h.evidence,
                        "created_at": h.created_at.isoformat(),
                    }
                    for h in histories
                ],
            }
        )
    return items


@api_router.put("/tracker/items/{match_id}/status")
def update_tracker_item_status(
    match_id: int,
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.services import tracking_service
    from app.models.tracking import ApplicationRecord

    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")

    rec = tracking_service.get_or_create_application_record(db, job_id=match.job_id, match_id=match.id)
    to_status = payload.get("status", "")
    notes = payload.get("notes")
    evidence = payload.get("evidence")

    try:
        updated_rec = tracking_service.update_application_status(
            db=db,
            record_id=rec.id,
            to_status=to_status,
            notes=notes,
            evidence=evidence,
            actor="user",
        )
        match.decision_notes = notes
        db.commit()
        return {
            "record_id": updated_rec.id,
            "match_id": match.id,
            "status": updated_rec.status,
            "notes": updated_rec.notes,
            "evidence": updated_rec.confirmation_evidence,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.get("/reminders", response_model=list[dict[str, object]])
def list_reminders(
    status: str | None = None,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from app.services import tracking_service
    from app.models.outreach import Company
    from app.models.tracking import ApplicationRecord
    from app.models.matching import Job

    reminders = tracking_service.list_follow_up_reminders(db, status=status)
    results = []
    for r in reminders:
        comp_name = None
        if r.company_id:
            c = db.get(Company, r.company_id)
            comp_name = c.name if c else None
        elif r.application_record_id:
            app_rec = db.get(ApplicationRecord, r.application_record_id)
            if app_rec:
                job = db.get(Job, app_rec.job_id)
                comp_name = job.company_name if job else None

        results.append(
            {
                "id": r.id,
                "due_at": r.due_at.isoformat(),
                "reason": r.reason,
                "status": r.status,
                "notes": r.notes or "",
                "company_id": r.company_id,
                "company_name": comp_name,
                "application_record_id": r.application_record_id,
                "created_at": r.created_at.isoformat(),
            }
        )
    return results


@api_router.post("/reminders", status_code=status.HTTP_201_CREATED)
def create_reminder(
    payload: dict,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.services import tracking_service

    due_at_str = payload.get("due_at")
    if not due_at_str:
        raise HTTPException(status_code=400, detail="due_at is required")
    try:
        due_at = datetime.fromisoformat(due_at_str)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid ISO due_at datetime") from exc

    rem = tracking_service.create_follow_up_reminder(
        db=db,
        due_at=due_at,
        reason=payload.get("reason", "Follow-up"),
        application_record_id=payload.get("application_record_id"),
        company_id=payload.get("company_id"),
        notes=payload.get("notes"),
    )
    db.commit()
    return {"id": rem.id, "status": rem.status, "reason": rem.reason}


@api_router.put("/reminders/{reminder_id}/status")
def update_reminder(
    reminder_id: int,
    payload: dict,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.services import tracking_service

    status_val = payload.get("status", "completed")
    notes = payload.get("notes")
    try:
        rem = tracking_service.update_reminder_status(db, reminder_id, status=status_val, notes=notes)
        db.commit()
        return {"id": rem.id, "status": rem.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.get("/scheduler/settings")
def get_scheduler_settings(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.foundation import SystemSetting

    enabled_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "scheduled_discovery_enabled"))
    freq_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "scheduled_discovery_frequency"))
    time_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "scheduled_discovery_time"))
    last_run_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "last_scheduled_discovery_at"))

    enabled = bool(enabled_row.value_bool) if enabled_row else False
    frequency = freq_row.value_text if freq_row and freq_row.value_text else "daily"
    preferred_time = time_row.value_text if time_row and time_row.value_text else "09:00"
    last_run_at = last_run_row.value_text if last_run_row else None

    next_run_at: str | None = None
    if enabled:
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        tz = ZoneInfo("Asia/Kolkata")
        now_ist = datetime.now(tz)
        try:
            hh, mm = (int(x) for x in preferred_time.split(":", 1))
        except Exception:
            hh, mm = 9, 0
        candidate = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if candidate <= now_ist:
            delta_days = 7 if frequency == "weekly" else 1
            candidate = candidate + timedelta(days=delta_days)
        next_run_at = candidate.isoformat()

    return {
        "enabled": enabled,
        "frequency": frequency,
        "preferred_time": preferred_time,
        "last_run_at": last_run_at,
        "next_run_at": next_run_at,
        "timezone": "Asia/Kolkata",
    }


@api_router.put("/scheduler/settings")
def update_scheduler_settings(
    payload: dict,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if "enabled" in payload:
        profile_service.set_control(db, "scheduled_discovery_enabled", bool(payload["enabled"]))
    if "frequency" in payload:
        profile_service.set_text_control(db, "scheduled_discovery_frequency", str(payload["frequency"]))
    if "preferred_time" in payload:
        profile_service.set_text_control(db, "scheduled_discovery_time", str(payload["preferred_time"]))
    db.commit()
    return {"status": "updated"}


@api_router.get("/automation/config")
def get_automation_config(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.foundation import SystemSetting

    mode_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "automation_mode"))
    credits_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "daily_credit_allocation"))
    age_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "max_posting_age_days"))
    mode = mode_row.value_text if mode_row and mode_row.value_text in {"discovery_only", "automatic_preparation", "approved_execution"} else "discovery_only"
    daily_credits = int(credits_row.value_text) if credits_row and credits_row.value_text and credits_row.value_text.isdigit() else 12
    max_age = int(age_row.value_text) if age_row and age_row.value_text and age_row.value_text.isdigit() else 30
    return {
        "automation_mode": mode,
        "daily_credit_allocation": daily_credits,
        "max_posting_age_days": max_age,
    }


@api_router.put("/automation/config")
def update_automation_config(
    payload: dict,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if "automation_mode" in payload:
        mode = str(payload["automation_mode"])
        if mode not in {"discovery_only", "automatic_preparation", "approved_execution"}:
            raise HTTPException(status_code=400, detail="Invalid automation_mode")
        profile_service.set_text_control(db, "automation_mode", mode)
    if "daily_credit_allocation" in payload:
        profile_service.set_text_control(db, "daily_credit_allocation", str(max(1, min(12, int(payload["daily_credit_allocation"])))))
    if "max_posting_age_days" in payload:
        profile_service.set_text_control(db, "max_posting_age_days", str(max(1, int(payload["max_posting_age_days"]))))
    db.commit()
    return get_automation_config(_session=_session, db=db)


@api_router.get("/automation/daily-summary")
def get_automation_daily_summary(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from sqlalchemy import func
    from app.models.outreach import OutreachDraft
    from app.models.email import EmailAttempt
    from app.models.discovery import Task

    summary = dashboard_summary(_session=_session, db=db)
    counts: dict[str, int] = summary["counts"]  # type: ignore[assignment]
    recruiter_emails_prepared = db.scalar(select(func.count(OutreachDraft.id)).where(OutreachDraft.channel == "email_draft")) or 0
    recruiter_emails_sent = db.scalar(select(func.count(EmailAttempt.id)).where(EmailAttempt.status == "sent")) or 0
    failed_ops = db.scalar(select(func.count(Task.id)).where(Task.status == "failed")) or 0

    from app.models.matching import Job
    open_internships = db.scalar(
        select(func.count(Job.id)).where(
            Job.employment_type == "internship",
            Job.is_closed == False,
            Job.is_archived == False,
            (Job.verification_status.is_(None) | (Job.verification_status != "expired_closed")),
        )
    ) or 0
    closed_and_expired = db.scalar(
        select(func.count(Job.id)).where(
            Job.employment_type == "internship",
            (Job.is_closed == True) | (Job.is_archived == True) | (Job.verification_status == "expired_closed"),
        )
    ) or 0

    return {
        "new_internships_discovered": open_internships + closed_and_expired,
        "currently_open_internships": open_internships,
        "closed_and_expired_internships": closed_and_expired,
        "relevant_internships": counts.get("eligible", 0),
        "applications_prepared": counts.get("packages_prepared", 0),
        "applications_awaiting_approval": counts.get("approved", 0),
        "confirmed_applications": counts.get("confirmed_applications", 0),
        "recruiter_emails_prepared": recruiter_emails_prepared,
        "recruiter_emails_sent": recruiter_emails_sent,
        "responses_received": counts.get("responses", 0),
        "interview_opportunities": counts.get("interviews", 0),
        "failed_operations": failed_ops,
    }


@api_router.get("/analytics/summary", response_model=analytics_service.AnalyticsSummaryOut)
def get_analytics(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> analytics_service.AnalyticsSummaryOut:
    return analytics_service.get_analytics_summary(db)


@api_router.get("/analytics/export.csv")
def export_analytics_csv(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> Response:
    csv_text = analytics_service.export_analytics_csv(db)
    return Response(content=csv_text, media_type="text/csv")


@api_router.post("/jobs/import", response_model=discovery_service.JobOut, status_code=status.HTTP_201_CREATED)
def import_job(
    payload: discovery_service.ManualJobImport,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> discovery_service.JobOut:
    out = discovery_service.import_manual_job(db, payload)
    job_row = db.get(Job, out.id)
    if job_row:
        matching_service.score_job_for_profile(db, enc, job_row)
    db.flush()
    return out


@api_router.post("/discovery/scan")
def run_discovery_scan(
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, object]:
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "code": "LEGACY_ATS_RETIRED",
            "message": "Legacy company-board ATS scanning is retired. Use Platform Discovery (/api/v1/discovery/platform-search).",
        },
    )
    source = payload.get("source", "greenhouse").lower()
    board = payload.get("board_token", "").strip()
    if source not in {"greenhouse", "lever", "ashby"} or not board:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SOURCE", "message": "Provide source (greenhouse/lever/ashby) and board_token."},
        )
    if source == "greenhouse":
        items = discovery_service.fetch_greenhouse_board(board)
    elif source == "lever":
        items = discovery_service.fetch_lever_board(board)
    else:
        items = discovery_service.fetch_ashby_board(board)

    imported = 0
    duplicates_skipped = 0
    internships_identified = 0
    matched = 0
    eligible = 0
    review = 0
    excluded = 0

    for item in items:
        title_lower = item["title"].lower()
        
        # Whole-word internship classification
        import re
        is_intern = bool(re.search(r"\b(intern|internship|trainee|fellow|fellowship)\b", title_lower))
        is_senior = bool(re.search(r"\b(manager|lead|director|senior|vp|executive|communications manager)\b", title_lower))
        if is_intern:
            internships_identified += 1
            emp_type = "internship"
        elif is_senior:
            emp_type = "full_time"
        else:
            emp_type = item.get("employment_type") or "unknown"

        # Stable external_job_id lookup to avoid false duplicate collisions
        existing_job = db.scalar(
            select(Job).join(JobOccurrence).where(
                JobOccurrence.source_id.in_(
                    select(Source.id).where(Source.board_identifier == board)
                ),
                JobOccurrence.external_job_id == item["external_job_id"],
            )
        )
        if existing_job is not None:
            existing_job.employment_type = emp_type
            existing_job.location_text = item["location_text"]
            if len(item["description_text"]) > len(existing_job.description_text or ""):
                existing_job.description_text = item["description_text"]
            duplicates_skipped += 1
            job_row = existing_job
        else:
            job_out = discovery_service.import_manual_job(
                db,
                discovery_service.ManualJobImport(
                    source_name=source,
                    external_job_id=item["external_job_id"],
                    company_name=board,
                    title=item["title"],
                    employment_type=emp_type,
                    location_text=item["location_text"],
                    description_text=item["description_text"],
                    apply_url=item["apply_url"],
                    original_posting_url=item.get("original_posting_url", item["apply_url"]),
                ),

            )
            imported += 1
            job_row = db.get(Job, job_out.id)  # type: ignore[assignment]

        if job_row is not None:
            m_out = matching_service.score_job_for_profile(db, enc, job_row)
            matched += 1
            if m_out.eligibility_status.value == "eligible":
                eligible += 1
            elif m_out.eligibility_status.value == "review":
                review += 1
            else:
                excluded += 1

    db.add(
        PersistedEvent(
            event_type="DISCOVERY_SCAN",
            summary=f"Scanned {source}/{board}: {len(items)} retrieved, {imported} new, {matched} matched",
        )
    )
    db.flush()
    return {
        "source": source,
        "board": board,
        "total_retrieved": len(items),
        "imported": imported,
        "duplicates_skipped": duplicates_skipped,
        "internships_identified": internships_identified,
        "matched": matched,
        "eligible": eligible,
        "review": review,
        "excluded": excluded,
    }


@api_router.get("/sources")
def list_sources(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from app.models.discovery import Source

    rows = db.scalars(select(Source).order_by(Source.id.asc())).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "company_name": r.company_name,
            "board_identifier": r.board_identifier,
            "careers_url": r.careers_url,
            "enabled": r.enabled,
            "verification_status": getattr(r, "verification_status", "unverified"),
            "last_verified_at": r.last_verified_at.isoformat() if r.last_verified_at is not None else None,
            "last_vacancy_count": getattr(r, "last_vacancy_count", None),
            "verification_notes": getattr(r, "verification_notes", None),
            "last_success_at": r.last_success_at.isoformat() if r.last_success_at else None,
        }
        for r in rows
    ]


@api_router.post("/sources/verify")
def verify_all_sources(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from datetime import UTC, datetime
    from app.models.discovery import Source

    sources = db.scalars(select(Source).where(Source.is_archived == False).order_by(Source.id.asc())).all()
    verified_results = []
    for s in sources:
        provider = s.name.split(":")[0] if ":" in s.name else s.name
        board = s.board_identifier
        if not board:
            s.verification_status = "no_board"
            s.verification_notes = "No board identifier specified"
            continue
        res = discovery_service.verify_ats_source(provider, board)
        s.verification_status = str(res.get("status", "unverified"))
        s.last_vacancy_count = int(str(res.get("count", 0) or 0))
        s.verification_notes = str(res.get("notes", ""))
        s.last_verified_at = datetime.now(UTC)
        verified_results.append({
            "id": s.id,
            "name": s.name,
            "board": board,
            "status": s.verification_status,
            "count": s.last_vacancy_count,
            "notes": s.verification_notes,
        })
    db.commit()
    return verified_results


@api_router.post("/sources", status_code=status.HTTP_201_CREATED)
def upsert_source(
    payload: dict[str, object],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.discovery import Source

    name = str(payload.get("name", "")).strip().lower()
    board = str(payload.get("board_identifier", "")).strip()
    company_name = str(payload.get("company_name", "")).strip() or None
    careers_url = str(payload.get("careers_url", "")).strip() or None
    enabled = bool(payload.get("enabled", True))
    if not name:
        raise HTTPException(status_code=400, detail={"code": "INVALID_SOURCE", "message": "name required"})
    row = db.scalar(select(Source).where(Source.name == name))
    if row is None:
        row = Source(name=name, board_identifier=board, company_name=company_name, careers_url=careers_url, enabled=enabled)
        db.add(row)
    else:
        if row.is_archived:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail={"code": "LEGACY_ATS_RETIRED", "message": "Archived legacy ATS sources cannot be re-enabled."},
            )
        row.board_identifier = board
        if company_name:
            row.company_name = company_name
        if careers_url:
            row.careers_url = careers_url
        row.enabled = enabled
    db.flush()
    return {
        "id": row.id,
        "name": row.name,
        "company_name": row.company_name,
        "board_identifier": row.board_identifier,
        "careers_url": row.careers_url,
        "enabled": row.enabled,
    }


@api_router.delete("/sources/{source_id}")
def delete_source(
    source_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    from app.models.discovery import Source

    row = db.get(Source, source_id)
    if row:
        db.delete(row)
        db.flush()
    return {"deleted": True}


@api_router.post("/discovery/scan-all", status_code=status.HTTP_410_GONE)
def scan_all_enabled_sources(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Legacy multi-company ATS scan is retired; never enable discovery or enqueue ATS scans."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "code": "LEGACY_ATS_RETIRED",
            "message": "Legacy multi-company ATS discovery is retired. Use Platform Discovery (/api/v1/discovery/platform-search).",
        },
    )


@api_router.get("/discovery/tasks/active")
def get_active_discovery_task(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Retrieve active or most recently updated discovery task for UI hydration after reload."""
    from app.models.discovery import Task

    # First check pending or running
    task = db.scalar(
        select(Task)
        .where(Task.task_type.in_(["platform_search", "discovery_scan"]), Task.status.in_(["pending", "running", "cancelling"]))
        .order_by(Task.id.desc())
        .limit(1)
    )
    if task is None:
        # Check most recent completed/cancelled/failed task
        task = db.scalar(
            select(Task)
            .where(Task.task_type.in_(["platform_search", "discovery_scan"]))
            .order_by(Task.id.desc())
            .limit(1)
        )

    if task is None:
        return {"has_active": False, "task": None}

    progress = {}
    try:
        progress = json.loads(task.payload_json or "{}")
    except Exception:
        pass

    return {
        "has_active": task.status in {"pending", "running", "cancelling"},
        "task": {
            "task_id": task.id,
            "task_type": task.task_type,
            "status": task.status,
            "progress": progress,
            "created_at": task.created_at.isoformat() if task.created_at else None,
        },
    }


@api_router.get("/discovery/tasks/{task_id}")
def get_discovery_task_status(
    task_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Check live progress and status of a discovery scan task."""
    from app.models.discovery import Task

    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    import json
    progress = {}
    try:
        progress = json.loads(task.payload_json or "{}")
    except Exception:
        pass

    return {
        "task_id": task.id,
        "task_type": task.task_type,
        "status": task.status,
        "progress": progress,
        "created_at": task.created_at.isoformat() if task.created_at else None,
    }


@api_router.post("/discovery/tasks/{task_id}/cancel")
def cancel_discovery_task(
    task_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Request cancellation of an in-flight discovery task."""
    from app.models.discovery import Task

    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    if task.status in {"pending", "running"}:
        task.status = "cancelling"
        profile_service.set_control(db, "discovery_enabled", False)
        db.commit()

    return {"task_id": task.id, "status": task.status}


@api_router.get("/queue/matches", response_model=list[MatchOut])
def get_queue_matches(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[MatchOut]:
    """Retrieve all approved opportunities independently for Application Queue without pagination limits."""
    occ_sub = (
        select(
            JobOccurrence.job_id,
            case((func.count(func.distinct(JobOccurrence.apply_url)) == 1, func.min(JobOccurrence.apply_url)), else_="").label("apply_url"),
            func.min(JobOccurrence.original_posting_url).label("original_posting_url"),
            func.min(JobOccurrence.external_job_id).label("external_job_id"),
            func.min(Source.name).label("source_name"),
            func.min(Source.board_identifier).label("board_identifier"),
        )
        .outerjoin(Source, JobOccurrence.source_id == Source.id)
        .group_by(JobOccurrence.job_id)
        .subquery()
    )

    stmt = (
        select(
            Match,
            Job,
            occ_sub.c.apply_url,
            occ_sub.c.original_posting_url,
            occ_sub.c.external_job_id,
            occ_sub.c.source_name,
            occ_sub.c.board_identifier,
        )
        .join(Job, Match.job_id == Job.id)
        .outerjoin(occ_sub, occ_sub.c.job_id == Job.id)
        .where(
            Match.owner_id == "local_user",
            Match.candidate_decision == "approved",
            Job.is_archived == False,
            Job.is_closed == False,
            Match.requires_revalidation == False,
        )
        .order_by(Match.decided_at.desc().nullslast(), Match.fit_score.desc())
    )

    from app.services.application_service import resolve_display_apply_url
    rows_all = db.execute(stmt).all()
    job_ids_page = [job.id for _, job, *_ in rows_all]
    urls_by_job: dict[int, list[str | None]] = {}
    if job_ids_page:
        for jid, u in db.execute(select(JobOccurrence.job_id, JobOccurrence.apply_url).where(JobOccurrence.job_id.in_(job_ids_page))).all():
            urls_by_job.setdefault(jid, []).append(u)

    items: list[MatchOut] = []
    for row, job, apply_url, orig_url, ext_id, src_name, board_id in rows_all:
        apply_url = resolve_display_apply_url(urls_by_job.get(job.id, []))
        items.append(
            MatchOut(
                id=row.id,
                job_id=row.job_id,
                company_name=job.company_name,
                job_title=job.title,
                profile_revision=row.profile_revision,
                eligibility_status=EligibilityStatus(row.eligibility_status),
                fit_score=row.fit_score,
                ranker_version=row.ranker_version,
                explanation=MatchExplanation.model_validate_json(row.explanation_json),
                candidate_decision=row.candidate_decision,
                decision_notes=row.decision_notes,
                decided_at=row.decided_at,
                location_text=job.location_text,
                remote_scope=job.remote_scope,
                stipend_min=job.stipend_min,
                stipend_currency=job.stipend_currency,
                stipend_period=job.stipend_period,
                apply_url=apply_url or "",
                original_posting_url=orig_url or apply_url or "",
                source_provider=src_name or "",
                source_board=board_id or "",
                external_job_id=ext_id or "",
                description_text=job.description_text or "",
                verification_status=job.verification_status,
                source_evidence=job.source_evidence,
                posted_at=job.posted_at,
                updated_at=row.updated_at,
            )
        )
    return items



@api_router.post("/matches/bulk-decision")
def bulk_decide_matches(
    payload: dict,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict:
    """Record decisions for multiple matches in bulk (approved or rejected)."""
    match_ids = payload.get("match_ids", [])
    decision = payload.get("decision")
    notes = payload.get("notes")

    if decision not in {"approved", "rejected", None}:
        raise HTTPException(status_code=400, detail="Invalid decision")

    now = datetime.now(UTC)
    stmt = (
        update(Match)
        .where(Match.id.in_(match_ids), Match.owner_id == "local_user")
        .values(candidate_decision=decision, decision_notes=notes, decided_at=now)
    )
    res_exec: Any = db.execute(stmt)
    db.commit()
    return {"updated": res_exec.rowcount, "decision": decision}


@api_router.post("/matches/{match_id}/decision")
def decide_match(
    match_id: int,
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    decision = payload.get("decision", "").lower()
    if decision not in {"approved", "rejected"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DECISION", "message": "Decision must be 'approved' or 'rejected'."},
        )
    row = db.get(Match, match_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Match not found"},
        )
    row.candidate_decision = decision
    row.decision_notes = payload.get("notes")
    row.decided_at = datetime.now(timezone.utc)
    profile_service.record_audit(db, "MATCH_DECISION", f"Match id={match_id} marked {decision}")
    db.add(PersistedEvent(event_type="MATCH_DECISION", summary=f"Match #{match_id}: {decision}"))
    db.flush()
    return {"match_id": match_id, "decision": decision}


@api_router.get("/onboarding/status")
def get_onboarding_status(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    controls = profile_service.get_controls(db)
    from sqlalchemy import select
    from app.models.foundation import SystemSetting

    row = db.scalar(select(SystemSetting).where(SystemSetting.key == "onboarding_completed"))
    completed = bool(row.value_bool) if row is not None else False
    return {
        "completed": completed,
        "dry_run": controls.dry_run,
        "outbound_kill_switch": controls.outbound_kill_switch,
    }


@api_router.post("/onboarding/complete")
def complete_onboarding(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, bool]:
    # Validate profile & preferences exist before marking complete
    profile_service.read_profile(db, enc)
    profile_service.read_preferences(db, enc)
    profile_service.set_control(db, "onboarding_completed", True)
    return {"completed": True}


@api_router.post("/resume/parse", response_model=resume_parser.ParsedResumeOut)
async def parse_resume(
    file: UploadFile = File(...),
    _session: str = Depends(require_session),
) -> resume_parser.ParsedResumeOut:
    content = await file.read()
    try:
        return resume_parser.parse_resume_bytes(file.filename or "resume.pdf", content)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RESUME", "message": str(exc)},
        ) from exc


@api_router.get("/resume/versions")
def list_resume_versions(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from app.models.preparation import ResumeVersion

    rows = db.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.owner_id == "local_user")
        .order_by(ResumeVersion.id.desc())
    ).all()
    return [
        {
            "id": r.id,
            "label": r.label,
            "filename": r.filename or r.label,
            "is_active": r.is_active,
            "version": r.version,
            "content_hash": r.content_hash,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@api_router.post("/resume/versions", status_code=status.HTTP_201_CREATED)
async def upload_resume_version(
    file: UploadFile = File(...),
    label: str = Form(default="Main Resume"),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, object]:
    import hashlib
    from app.models.preparation import ResumeVersion

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume exceeds 5 MB limit.")

    c_hash = hashlib.sha256(content).hexdigest()
    # Encrypt binary as base64 in database
    import base64

    b64_content = base64.b64encode(content).decode("ascii")
    enc_content = enc.encrypt(b64_content)

    # Deactivate existing active resumes
    existing = db.scalars(select(ResumeVersion).where(ResumeVersion.owner_id == "local_user")).all()
    for ex in existing:
        ex.is_active = False

    new_ver = ResumeVersion(
        owner_id="local_user",
        label=label,
        filename=file.filename or label,
        is_active=True,
        content_hash=c_hash,
        encrypted_content=enc_content,
        version=len(existing) + 1,
    )
    db.add(new_ver)
    db.commit()
    db.refresh(new_ver)
    return {
        "id": new_ver.id,
        "label": new_ver.label,
        "filename": new_ver.filename,
        "is_active": new_ver.is_active,
        "version": new_ver.version,
        "content_hash": new_ver.content_hash,
        "created_at": new_ver.created_at.isoformat() if new_ver.created_at else None,
    }


@api_router.put("/resume/versions/{version_id}/activate")
def activate_resume_version(
    version_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.preparation import ResumeVersion

    resumes = db.scalars(select(ResumeVersion).where(ResumeVersion.owner_id == "local_user")).all()
    target = None
    for r in resumes:
        if r.id == version_id:
            r.is_active = True
            target = r
        else:
            r.is_active = False
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume version not found.")
    db.commit()
    return {"id": target.id, "is_active": True, "label": target.label}


@api_router.get("/resume/versions/{version_id}/download")
def download_resume_version(
    version_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> Response:
    import base64
    from app.models.preparation import ResumeVersion

    resume = db.scalar(
        select(ResumeVersion).where(ResumeVersion.id == version_id, ResumeVersion.owner_id == "local_user")
    )
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume version not found.")

    b64_content = enc.decrypt(resume.encrypted_content)
    raw_bytes = base64.b64decode(b64_content)
    media_type = "application/pdf" if (resume.filename or "").lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{resume.filename or "resume"}"'},
    )


@api_router.delete("/resume/versions/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume_version(
    version_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> None:
    from app.models.preparation import ResumeVersion

    resume = db.scalar(
        select(ResumeVersion).where(ResumeVersion.id == version_id, ResumeVersion.owner_id == "local_user")
    )
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume version not found.")
    db.delete(resume)
    db.commit()


@api_router.get("/answer-bank")
def list_answer_bank(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    from app.models.preparation import AnswerBankEntry

    rows = db.scalars(select(AnswerBankEntry).where(AnswerBankEntry.owner_id == "local_user")).all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "question_pattern": r.question_pattern,
            "answer_text": r.answer_text,
            "status": r.status,
            "version": r.version,
        }
        for r in rows
    ]


@api_router.post("/answer-bank", status_code=status.HTTP_201_CREATED)
def create_answer_bank_entry(
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.preparation import AnswerBankEntry

    entry = AnswerBankEntry(
        owner_id="local_user",
        category=payload.get("category", "general"),
        question_pattern=payload["question_pattern"],
        answer_text=payload["answer_text"],
        status="verified",
        reusable=True,
    )
    db.add(entry)
    db.flush()
    return {
        "id": entry.id,
        "category": entry.category,
        "question_pattern": entry.question_pattern,
        "answer_text": entry.answer_text,
        "status": entry.status,
    }


@api_router.put("/answer-bank/{entry_id}")
def update_answer_bank_entry(
    entry_id: int,
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.preparation import AnswerBankEntry

    entry = db.scalar(
        select(AnswerBankEntry).where(AnswerBankEntry.id == entry_id, AnswerBankEntry.owner_id == "local_user")
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer bank entry not found.")
    if "category" in payload:
        entry.category = payload["category"]
    if "question_pattern" in payload:
        entry.question_pattern = payload["question_pattern"]
    if "answer_text" in payload:
        entry.answer_text = payload["answer_text"]
    entry.version += 1
    db.commit()
    return {
        "id": entry.id,
        "category": entry.category,
        "question_pattern": entry.question_pattern,
        "answer_text": entry.answer_text,
        "status": entry.status,
        "version": entry.version,
    }


@api_router.delete("/answer-bank/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_answer_bank_entry(
    entry_id: int,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> None:
    from app.models.preparation import AnswerBankEntry

    entry = db.scalar(
        select(AnswerBankEntry).where(AnswerBankEntry.id == entry_id, AnswerBankEntry.owner_id == "local_user")
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer bank entry not found.")
    db.delete(entry)
    db.commit()


@api_router.get("/ai/settings")
def get_ai_settings(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    from app.models.foundation import SystemSetting

    consent_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "cloud_ai_consent"))
    model_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "selected_ai_model"))
    routing_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "ai_task_routing"))
    token_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "ai_token_budget"))
    fallback_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "ai_offline_fallback"))

    return {
        "cloud_ai_consent": bool(consent_row.value_bool) if consent_row else False,
        "selected_model": model_row.value_text if model_row and model_row.value_text else "openai/gpt-oss-120b",
        "task_routing": routing_row.value_text if routing_row and routing_row.value_text else "auto",
        "token_budget": int(token_row.value_text) if token_row and token_row.value_text else 2000,
        "offline_fallback": bool(fallback_row.value_bool) if fallback_row else True,
        "groq_configured": bool(settings.groq_api_key),
        "available_models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
    }


@api_router.put("/ai/settings")
def update_ai_settings(
    payload: dict[str, object],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.foundation import SystemSetting

    if "cloud_ai_consent" in payload:
        consent_val = bool(payload["cloud_ai_consent"])
        row = db.scalar(select(SystemSetting).where(SystemSetting.key == "cloud_ai_consent"))
        if not row:
            row = SystemSetting(key="cloud_ai_consent", value_bool=consent_val)
            db.add(row)
        else:
            row.value_bool = consent_val

    if "selected_model" in payload:
        model_val = str(payload["selected_model"])
        row = db.scalar(select(SystemSetting).where(SystemSetting.key == "selected_ai_model"))
        if not row:
            row = SystemSetting(key="selected_ai_model", value_bool=False, value_text=model_val)
            db.add(row)
        else:
            row.value_text = model_val

    if "task_routing" in payload:
        routing_val = str(payload["task_routing"])
        row = db.scalar(select(SystemSetting).where(SystemSetting.key == "ai_task_routing"))
        if not row:
            row = SystemSetting(key="ai_task_routing", value_bool=False, value_text=routing_val)
            db.add(row)
        else:
            row.value_text = routing_val

    if "token_budget" in payload:
        token_val = str(payload["token_budget"])
        row = db.scalar(select(SystemSetting).where(SystemSetting.key == "ai_token_budget"))
        if not row:
            row = SystemSetting(key="ai_token_budget", value_bool=False, value_text=token_val)
            db.add(row)
        else:
            row.value_text = token_val

    if "offline_fallback" in payload:
        fallback_val = bool(payload["offline_fallback"])
        row = db.scalar(select(SystemSetting).where(SystemSetting.key == "ai_offline_fallback"))
        if not row:
            row = SystemSetting(key="ai_offline_fallback", value_bool=fallback_val)
            db.add(row)
        else:
            row.value_bool = fallback_val

    db.commit()
    return {"status": "saved"}


@api_router.get("/ai/status")
def get_ai_status(
    _session: str = Depends(require_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Return AI provider availability without ever exposing GROQ_API_KEY."""
    return {
        "default_provider": "deterministic_template_v1",
        "groq_configured": bool(settings.groq_api_key),
        "groq_models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
        "ollama_endpoint": "http://127.0.0.1:11434",
    }


@api_router.post("/ai/test-groq")
def test_groq_connection(
    _session: str = Depends(require_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Test Groq connectivity without ever returning or logging the API key."""
    if not settings.groq_api_key:
        return {"connected": False, "detail": "GROQ_API_KEY not configured in backend .env"}
    import httpx

    try:
        with httpx.Client(timeout=5.0, follow_redirects=False) as client:
            resp = client.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            )
            return {"connected": resp.status_code == 200, "status_code": resp.status_code}
    except Exception:
        return {"connected": False, "detail": "Groq connection failed"}


# ==============================================================================
# PLATFORM-FIRST INTERNSHIP DISCOVERY & GMAIL REVOCATION
# ==============================================================================

from pydantic import BaseModel


class PlatformSearchRequest(BaseModel):
    platform_ids: list[str]
    use_saved_preferences: bool = True
    retrieval_methods: list[str] = ["email_alerts"]
    lookback_days: int = 7
    label_ids: list[str] | None = None


@api_router.get("/platforms")
def list_platforms(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> list[dict[str, object]]:
    from app.services import platform_service
    plats = platform_service.ensure_platforms_seeded(db)
    gmail_state = platform_service.get_gmail_connection_state(db)
    prefs = profile_service.read_preferences(db, enc)
    return [
        platform_service.serialize_platform(
            p,
            gmail_state=gmail_state,
            domains=[str(d) for d in (getattr(prefs, "preferred_domains", None) or [])],
            locations=[str(loc) for loc in prefs.allowed_locations],
            min_stipend=prefs.min_stipend_amount or 7000,
        )
        for p in plats
    ]


@api_router.post("/platforms/{platform_id}/toggle")
def toggle_platform(
    platform_id: str,
    payload: dict[str, bool],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.discovery import Platform
    from app.services import platform_service
    platform_service.ensure_platforms_seeded(db)
    plat = db.scalar(select(Platform).where(Platform.platform_id == platform_id))
    if not plat:
        raise HTTPException(status_code=404, detail="Platform not found")
    plat.enabled = bool(payload.get("enabled", True))
    db.commit()
    return {"platform_id": plat.platform_id, "enabled": plat.enabled}


@api_router.post("/discovery/platform-search", status_code=status.HTTP_202_ACCEPTED)
def start_platform_search(
    payload: PlatformSearchRequest,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Queue a background platform_search task for ONLY the selected platform_ids."""
    from app.models.discovery import Task
    if not payload.platform_ids:
        raise HTTPException(status_code=400, detail="Select at least one platform.")

    # Deduplicate if an identical platform_search task is already pending/running
    active_tasks = db.scalars(
        select(Task).where(
            Task.task_type == "platform_search",
            Task.status.in_(["pending", "running"]),
        )
    ).all()
    req_set = sorted(set(payload.platform_ids))
    req_methods = sorted(set(payload.retrieval_methods))
    for t in active_tasks:
        try:
            t_raw = json.loads(t.payload_json or "{}")
            t_data = t_raw.get("request", t_raw)
            if (
                sorted(set(t_data.get("platform_ids", []))) == req_set
                and sorted(set(t_data.get("retrieval_methods", ["email_alerts"]))) == req_methods
            ):
                return {
                    "task_id": t.id,
                    "status": t.status,
                    "platform_ids": req_set,
                }
        except Exception:
            pass

    req_payload = {
        "platform_ids": req_set,
        "use_saved_preferences": payload.use_saved_preferences,
        "retrieval_methods": payload.retrieval_methods,
        "lookback_days": payload.lookback_days,
        "label_ids": payload.label_ids,
    }
    task = discovery_service.enqueue_task(db, "platform_search", json.dumps({"request": req_payload, "progress": {}}))
    db.commit()
    return {
        "task_id": task.id,
        "status": "queued",
        "platform_ids": req_set,
    }


@api_router.get("/discovery/malformed-preview")
def preview_malformed_jobs(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Preview active jobs with invalid/malformed titles or employer names before quarantining."""
    from app.services.alert_parser import is_valid_employer_name, is_valid_job_title

    active_jobs = db.scalars(
        select(Job).where(Job.is_archived == False).order_by(Job.id.desc()).limit(500)
    ).all()
    malformed = []
    for j in active_jobs:
        if not is_valid_job_title(j.title) or not is_valid_employer_name(j.company_name):
            malformed.append({
                "id": j.id,
                "title": j.title,
                "company_name": j.company_name,
                "source_platform": j.source_platform,
                "retrieval_method": j.retrieval_method,
            })
    return {"count": len(malformed), "items": malformed}


@api_router.post("/discovery/quarantine-malformed")
def quarantine_malformed_jobs(
    payload: dict[str, list[int]],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Archive only explicitly approved malformed job IDs while preserving history."""
    from app.services.alert_parser import is_valid_employer_name, is_valid_job_title

    raw_ids = payload.get("job_ids") if isinstance(payload, dict) else None
    if not raw_ids:
        raise HTTPException(status_code=400, detail="Provide explicit job_ids to quarantine.")

    approved_job_ids = set(
        db.scalars(select(Match.job_id).where(Match.candidate_decision == "approved")).all()
    )
    active_jobs = db.scalars(select(Job).where(Job.is_archived == False, Job.id.in_(set(raw_ids)))).all()
    quarantined_ids: list[int] = []
    for j in active_jobs:
        if j.id in approved_job_ids:
            continue
        if not is_valid_job_title(j.title) or not is_valid_employer_name(j.company_name):
            j.is_archived = True
            quarantined_ids.append(j.id)
    db.commit()
    return {"quarantined_count": len(quarantined_ids), "job_ids": quarantined_ids}


@api_router.get("/discovery/search-budget")
def get_discovery_search_budget(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    from app.services import web_search_service
    return web_search_service.get_search_budget(db)


@api_router.post("/discovery/reprocess-alerts")
def reprocess_platform_alerts(
    payload: dict[str, list[str]],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, object]:
    """Explicitly reprocess previously retrieved message IDs for the current Gmail account and selected platforms."""
    from datetime import UTC, datetime
    import httpx
    from app.models.email import OAuthConnection, ProcessedGmailMessage
    from app.services import matching_service
    from app.services.alert_parser import extract_mime_content, parse_job_alert_email_multi

    platform_ids = [p.strip().lower() for p in payload.get("platform_ids", []) if p.strip()]
    if not platform_ids:
        raise HTTPException(status_code=400, detail="Provide platform_ids to reprocess.")

    conn = db.scalar(select(OAuthConnection).where(OAuthConnection.provider == "gmail", OAuthConnection.revoked == False))
    if not conn or not conn.account_email:
        raise HTTPException(status_code=403, detail="Gmail is not connected.")

    access_token = email_service.get_valid_gmail_access_token(db)
    proc_rows = db.scalars(
        select(ProcessedGmailMessage).where(
            ProcessedGmailMessage.account_email == conn.account_email,
            ProcessedGmailMessage.platform_id.in_(platform_ids),
        )
    ).all()

    ingested_ids: list[int] = []
    messages_reprocessed = 0
    with httpx.Client(timeout=15.0) as client:
        headers = {"Authorization": f"Bearer {access_token}"}
        for pm in proc_rows:
            get_resp = client.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{pm.gmail_message_id}",
                headers=headers,
                params={"format": "full"},
            )
            if get_resp.status_code != 200:
                continue
            messages_reprocessed += 1
            msg_data = get_resp.json()
            internal_ms = msg_data.get("internalDate")
            received_dt = (
                datetime.fromtimestamp(int(internal_ms) / 1000.0, tz=UTC)
                if internal_ms
                else pm.received_at
            )
            msg_payload = msg_data.get("payload", {})
            hdrs = {h.get("name", "").lower(): h.get("value", "") for h in msg_payload.get("headers", [])}
            subject = hdrs.get("subject", "")
            sender = hdrs.get("from", "")
            body_text, html_links = extract_mime_content(msg_payload)

            vacancies = parse_job_alert_email_multi(
                subject=subject,
                body_text=body_text,
                html_links=html_links,
                sender=sender,
                platform_hint=pm.platform_id,
                gmail_message_id=pm.gmail_message_id,
                gmail_thread_id=pm.gmail_thread_id,
                received_at=received_dt,
            )
            for v in vacancies:
                rec = discovery_service.convert_parsed_vacancy_to_normalized_record(v)
                if rec is None:
                    continue
                job, is_new = discovery_service.ingest_normalized_job(
                    db, rec, source_platform=pm.platform_id, retrieval_method="email_alerts"
                )
                matching_service.score_job_for_profile(db, enc, job)
                if is_new:
                    ingested_ids.append(job.id)

    db.commit()
    return {
        "status": "reprocessed",
        "platform_ids": platform_ids,
        "messages_reprocessed": messages_reprocessed,
        "new_jobs_ingested": len(ingested_ids),
        "job_ids": ingested_ids,
    }
