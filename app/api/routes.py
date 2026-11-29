import json

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, text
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
from app.schemas.foundation import (
    ControlStateOut,
    ControlToggleIn,
    FactCreate,
    FactOut,
    PreferenceOut,
    PreferenceUpdate,
    ProfileOut,
    ProfileUpdate,
)
from app.schemas.matching import EligibilityStatus, MatchExplanation, MatchOut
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
    return {"status": "ready"}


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
        samesite="strict",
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
    return profile_service.update_preferences(db, enc, payload)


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


@api_router.get("/matches", response_model=list[MatchOut])
def list_matches(
    eligibility: EligibilityStatus | None = Query(default=None),
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[MatchOut]:
    stmt = select(Match, Job).join(Job, Match.job_id == Job.id).where(Match.owner_id == "local_user")
    if eligibility is not None:
        stmt = stmt.where(Match.eligibility_status == eligibility.value)
    stmt = stmt.order_by(Match.fit_score.desc())
    results: list[MatchOut] = []
    for row, job in db.execute(stmt).all():
        results.append(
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
                updated_at=row.updated_at,
            )
        )
    return results


@api_router.get("/dashboard/summary")
def dashboard_summary(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    counts_rows = db.execute(
        select(Match.eligibility_status, func.count(Match.id))
        .where(Match.owner_id == "local_user")
        .group_by(Match.eligibility_status)
    ).all()
    counts = {status_val: cnt for status_val, cnt in counts_rows}
    latest_event_id = db.scalar(select(func.max(PersistedEvent.id))) or 0
    controls = profile_service.get_controls(db)
    return {
        "counts": {
            "eligible": counts.get("eligible", 0),
            "review": counts.get("review", 0),
            "excluded": counts.get("excluded", 0),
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
        return preparation_service.create_action_package(db, enc, payload)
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


@api_router.post("/companies", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreate,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> CompanyOut:
    return outreach_service.create_company(db, payload)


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


@api_router.post("/email/send", response_model=email_service.EmailSendResult)
def send_email(
    payload: email_service.EmailSendRequest,
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> email_service.EmailSendResult:
    try:
        return email_service.send_outreach_email(db, payload, email_service.FakeEmailTransport())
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


@api_router.post("/oauth/gmail/revoke")
def revoke_gmail_oauth(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return email_service.revoke_oauth(db)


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
) -> discovery_service.JobOut:
    return discovery_service.import_manual_job(db, payload)


@api_router.post("/discovery/scan")
def run_discovery_scan(
    payload: dict[str, str],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, object]:
    controls = profile_service.get_controls(db)
    if not controls.discovery_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "DISCOVERY_PAUSED", "message": "Discovery is currently paused."},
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
        emp_type = "internship" if "intern" in title_lower else "full_time"
        if emp_type == "internship":
            internships_identified += 1

        existing_job = db.scalar(
            select(Job).where(
                Job.company_name == board,
                Job.title == item["title"],
                Job.location_text == item["location_text"],
            )
        )
        if existing_job is not None:
            existing_job.employment_type = emp_type
            existing_job.location_text = item["location_text"]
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
                ),
            )
            imported += 1
            job_row = db.get(Job, job_out.id)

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
            "board_identifier": r.board_identifier,
            "enabled": r.enabled,
            "last_success_at": r.last_success_at.isoformat() if r.last_success_at else None,
        }
        for r in rows
    ]


@api_router.post("/sources", status_code=status.HTTP_201_CREATED)
def upsert_source(
    payload: dict[str, object],
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.models.discovery import Source

    name = str(payload.get("name", "")).strip().lower()
    board = str(payload.get("board_identifier", "")).strip()
    enabled = bool(payload.get("enabled", True))
    if not name:
        raise HTTPException(status_code=400, detail={"code": "INVALID_SOURCE", "message": "name required"})
    row = db.scalar(select(Source).where(Source.name == name))
    if row is None:
        row = Source(name=name, board_identifier=board, enabled=enabled)
        db.add(row)
    else:
        row.board_identifier = board
        row.enabled = enabled
    db.flush()
    return {"id": row.id, "name": row.name, "board_identifier": row.board_identifier, "enabled": row.enabled}


@api_router.post("/discovery/scan-all")
def scan_all_enabled_sources(
    _session: str = Depends(require_session),
    db: Session = Depends(get_db),
    enc: EncryptionService = Depends(get_encryption_service),
) -> dict[str, object]:
    from datetime import UTC, datetime
    from app.models.discovery import Source

    controls = profile_service.get_controls(db)
    if not controls.discovery_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "DISCOVERY_PAUSED", "message": "Discovery is paused."},
        )
    sources = db.scalars(select(Source).where(Source.enabled.is_(True))).all()
    results = []
    for src in sources:
        if not src.board_identifier:
            continue
        provider = src.name.split(":")[0]
        if provider not in {"greenhouse", "lever", "ashby"}:
            continue
        try:
            res = run_discovery_scan({"source": provider, "board_token": src.board_identifier}, _session, db, enc)
            src.last_success_at = datetime.now(UTC)
            results.append({"source": src.name, "status": "ok", **res})
        except Exception as exc:
            results.append({"source": src.name, "status": "error", "detail": str(exc)[:120]})
    db.flush()
    return {"scanned": len(results), "results": results}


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
