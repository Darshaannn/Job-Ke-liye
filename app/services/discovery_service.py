import hashlib
from datetime import UTC, datetime, timedelta
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.discovery import JobOccurrence, Source, Task
from app.models.matching import Job
from app.services import profile_service


import hashlib
import html
import logging
import re
from datetime import UTC, datetime, timedelta
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models.discovery import JobOccurrence, Source, Task
from app.models.matching import Job
from app.models.outreach import Company
from app.services import profile_service

logger = logging.getLogger("careerpilot.discovery")


class NormalizedJobRecord(BaseModel):
    """Unified normalized job record across all sources (Greenhouse, Lever, Ashby, Manual, Alert)."""
    model_config = ConfigDict(extra="ignore")
    source_id: int | None = None
    source_name: str
    board_identifier: str = ""
    external_job_id: str
    company_name: str
    title: str
    apply_url: str = ""
    original_posting_url: str = ""
    description_text: str
    location_text: str = "unknown"
    remote_scope: str = "unknown"
    employment_type: str = "internship"
    department: str | None = None
    work_arrangement: str | None = "unknown"
    country_eligibility: str | None = None
    internship_duration: str | None = None
    joining_requirements: str | None = None
    stipend_min: int | None = None
    stipend_max: int | None = None
    stipend_currency: str | None = None
    stipend_period: str = "unknown"
    posted_at: datetime | None = None
    updated_at: datetime | None = None


class ManualJobImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str = Field(default="manual", max_length=64)
    external_job_id: str = Field(min_length=1, max_length=120)
    company_name: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    employment_type: str = Field(default="internship", max_length=32)
    location_text: str = Field(default="unknown", max_length=120)
    remote_scope: str = Field(default="unknown", max_length=32)
    department: str | None = None
    work_arrangement: str | None = "unknown"
    country_eligibility: str | None = None
    internship_duration: str | None = None
    joining_requirements: str | None = None
    stipend_min: int | None = None
    stipend_max: int | None = None
    stipend_currency: str | None = None
    stipend_period: str = "unknown"
    description_text: str = Field(min_length=1, max_length=20000)
    apply_url: str = Field(default="", max_length=500)
    original_posting_url: str = Field(default="", max_length=500)
    posted_at: datetime | None = None


class JobOut(BaseModel):
    id: int
    canonical_hash: str
    company_name: str
    title: str
    location_text: str
    remote_scope: str
    stipend_min: int | None
    stipend_currency: str | None
    stipend_period: str


def _canonical_hash(
    company: str,
    title: str,
    location: str,
    source_name: str = "",
    external_job_id: str = "",
    original_posting_url: str = "",
) -> str:
    if external_job_id:
        raw = f"{source_name.strip().lower()}|ext|{external_job_id.strip()}"
    elif original_posting_url:
        raw = f"url|{original_posting_url.strip().lower()}"
    else:
        raw = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def classify_employment_type(title: str, raw_employment_type: str = "", description: str = "") -> str:
    """Rigorous employment classification preventing false positives (e.g. 'Internal Communications Manager')."""
    title_lower = title.lower()
    desc_lower = description[:1500].lower() if description else ""
    raw_type_lower = raw_employment_type.lower().strip()

    intern_pattern = r"\b(intern|internship|interns|trainee|traineeship|fellow|fellowship)\b"
    senior_pattern = r"\b(manager|lead|director|senior|sr|sr\.|vp|vice president|head|executive|account executive|sales manager|communications manager)\b"

    has_intern_title = bool(re.search(intern_pattern, title_lower))
    has_senior_title = bool(re.search(senior_pattern, title_lower))

    if has_senior_title and not has_intern_title:
        return "full_time"

    if has_intern_title:
        return "internship"

    if raw_type_lower in {"intern", "internship", "trainee", "fellowship"}:
        return "internship"

    if bool(re.search(r"\b(student intern|summer intern|fall intern|winter intern|spring intern)\b", desc_lower)):
        return "internship"

    if raw_type_lower in {"full_time", "fulltime", "permanent"}:
        return "full_time"
    if raw_type_lower in {"part_time", "parttime"}:
        return "part_time"
    if raw_type_lower in {"contract", "contractor"}:
        return "contract"

    return "unknown"


def parse_metadata_from_text(title: str, location: str, description: str) -> dict:
    """Extract metadata: work arrangement, duration, and country eligibility without guessing."""
    combined = f"{title} {location} {description[:2000]}".lower()

    # Work arrangement
    work_arrangement = "unknown"
    if "remote" in location.lower() or "remote" in title.lower():
        work_arrangement = "remote"
    elif "hybrid" in location.lower() or "hybrid" in title.lower() or "hybrid" in combined[:500]:
        work_arrangement = "hybrid"
    elif "onsite" in location.lower() or "on-site" in location.lower() or "in-office" in location.lower():
        work_arrangement = "onsite"

    # Internship duration
    duration = None
    m_dur = re.search(r"\b(\d+)\s*(month|months|mo|mos|week|weeks|wk|wks)\b", combined)
    if m_dur:
        duration = f"{m_dur.group(1)} {m_dur.group(2)}"

    # Country eligibility & remote scope
    country_eligibility = None
    remote_scope = "unknown"
    if re.search(r"\b(india|mumbai|bengaluru|bangalore|hyderabad|pune|gurgaon|delhi|noida)\b", combined):
        country_eligibility = "India"
        if work_arrangement == "remote":
            remote_scope = "remote_india"
    elif re.search(r"\b(us only|united states only|usa only|u\.s\. only|must reside in the us)\b", combined):
        country_eligibility = "US Only"
        remote_scope = "us_only"
    elif re.search(r"\b(worldwide|anywhere|global|all countries)\b", combined):
        country_eligibility = "Worldwide"
        if work_arrangement == "remote":
            remote_scope = "international_remote_india_eligible"

    return {
        "work_arrangement": work_arrangement,
        "internship_duration": duration,
        "country_eligibility": country_eligibility,
        "remote_scope": remote_scope,
    }


def convert_parsed_vacancy_to_normalized_record(v: object) -> NormalizedJobRecord | None:
    """Unified typed conversion from ParsedVacancy to NormalizedJobRecord.
    Never invents missing title, employer, employment_type, currency, or publication_date.
    """
    from app.services.alert_parser import ParsedVacancy
    if not isinstance(v, ParsedVacancy):
        return None
    if not v.title or not v.title.strip() or not v.employer_name or not v.employer_name.strip():
        return None

    if v.external_posting_id:
        ext_id = v.external_posting_id
    elif v.original_posting_url:
        ext_id = "url-" + hashlib.sha256(v.original_posting_url.encode("utf-8")).hexdigest()[:24]
    else:
        fp_src = f"{v.source_platform}|{v.employer_name.strip()}|{v.title.strip()}|{v.description[:200]}"
        ext_id = "fp-" + hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:24]

    return NormalizedJobRecord(
        source_name=v.source_platform,
        external_job_id=ext_id,
        company_name=v.employer_name.strip(),
        title=v.title.strip(),
        location_text=v.location or "unknown",
        remote_scope="unknown",
        work_arrangement=v.work_arrangement or "unknown",
        country_eligibility=v.country_eligibility,
        employment_type=v.employment_type or "unknown",
        stipend_min=v.stipend_min,
        stipend_max=v.stipend_max,
        stipend_currency=v.currency,
        stipend_period=v.compensation_period or "unknown",
        internship_duration=v.internship_duration,
        joining_requirements=v.joining_requirements,
        description_text=v.description or "",
        apply_url=v.application_url or "",
        original_posting_url=v.original_posting_url or "",
        posted_at=v.publication_date,
    )


def ingest_normalized_job(
    db: Session,
    record: NormalizedJobRecord,
    source_platform: str | None = None,
    retrieval_method: str | None = None,
) -> tuple[Job, bool]:
    """Wrapper around ingest_job_record that sets platform-first metadata."""
    job, is_new, _ = ingest_job_record(db, record)
    now = datetime.now(UTC)
    if source_platform:
        job.source_platform = source_platform
    if retrieval_method:
        job.retrieval_method = retrieval_method
    job.is_archived = False
    if not job.first_discovered_at:
        job.first_discovered_at = now
    if job.last_verified_at is None:
        job.last_verified_at = now
    db.flush()
    return job, is_new


def ingest_job_record(
    db: Session,
    record: NormalizedJobRecord,
    ctx=None,
    enc=None,
) -> tuple[Job, bool, bool]:
    """
    Unified Ingestion Pipeline.
    Returns: (job_instance, is_new, is_updated)
    Uses provider + board_identifier + external_job_id as the primary occurrence identifier.
    """
    from app.services import matching_service

    # 1. Ensure Source exists if source_id not provided
    source = None
    if record.source_id:
        source = db.get(Source, record.source_id)
    if source is None:
        source = db.scalar(select(Source).where(Source.name == record.source_name))
        if source is None:
            source = Source(
                name=record.source_name,
                board_identifier=record.board_identifier,
                company_name=record.company_name,
                enabled=True,
            )
            db.add(source)
            db.flush()

    # 2. Ensure Company record exists
    comp_name = record.company_name.strip()
    company = db.scalar(select(Company).where(Company.name == comp_name))
    if company is None:
        official_domain = f"{record.board_identifier.lower()}.com" if record.board_identifier else ""
        db.add(
            Company(
                name=comp_name,
                official_domain=official_domain,
                careers_url=source.careers_url or "",
                verification_status="verified",
                evidence_summary=f"Automated ATS ingestion: {record.source_name} ({record.board_identifier})",
            )
        )
        db.flush()

    # 3. Classify employment type and extract metadata
    emp_type = classify_employment_type(record.title, record.employment_type, record.description_text)
    meta = parse_metadata_from_text(record.title, record.location_text, record.description_text)
    effective_remote_scope = record.remote_scope if record.remote_scope != "unknown" else meta["remote_scope"]

    # 4. Lookup existing job via stable occurrence: (source_id, external_job_id)
    occ = db.scalar(
        select(JobOccurrence).where(
            JobOccurrence.source_id == source.id,
            JobOccurrence.external_job_id == record.external_job_id,
        )
    )

    is_new = False
    is_updated = False
    now = datetime.now(UTC)

    if occ is not None:
        # Existing job linked to this exact external ID
        job = db.get(Job, occ.job_id)
        if job is not None:
            # Check for updates - update changed job info even if new description is shorter
            changed = False
            if record.title and job.title != record.title:
                job.title = record.title
                changed = True
            if record.description_text and job.description_text != record.description_text:
                job.description_text = record.description_text
                changed = True
            if record.location_text and job.location_text != record.location_text:
                job.location_text = record.location_text[:120]
                changed = True
            if emp_type and job.employment_type != emp_type:
                job.employment_type = emp_type
                changed = True
            if record.department and job.department != record.department:
                job.department = record.department[:120]
                changed = True
            if record.apply_url and occ.apply_url != record.apply_url:
                occ.apply_url = record.apply_url
                changed = True
            if record.original_posting_url and occ.original_posting_url != record.original_posting_url:
                occ.original_posting_url = record.original_posting_url
                changed = True

            if record.stipend_min is not None and job.stipend_min != record.stipend_min:
                job.stipend_min = record.stipend_min
                job.stipend_max = record.stipend_max
                job.stipend_currency = record.stipend_currency
                job.stipend_period = record.stipend_period
                changed = True
            if meta["internship_duration"] and not job.internship_duration:
                job.internship_duration = meta["internship_duration"]
                changed = True
            if meta["country_eligibility"] and not job.country_eligibility:
                job.country_eligibility = meta["country_eligibility"]
                changed = True
            if job.is_closed:
                job.is_closed = False
                job.closed_at = None
                changed = True

            if changed:
                job.updated_at = now
                is_updated = True
        else:
            # Recreate missing job row if orphaned occurrence
            c_hash = _canonical_hash(
            comp_name,
            record.title,
            record.location_text,
            source_name=record.source_name,
            external_job_id=record.external_job_id,
            original_posting_url=record.original_posting_url or record.apply_url,
        )
            location_val = (record.location_text or "unknown")[:120]
            job = Job(
                canonical_hash=c_hash,
                company_name=comp_name,
                title=record.title[:200],
                employment_type=emp_type,
                location_text=location_val,
                remote_scope=effective_remote_scope,
                department=(record.department or "")[:120] if record.department else None,
                work_arrangement=meta["work_arrangement"],
                country_eligibility=meta["country_eligibility"],
                internship_duration=meta["internship_duration"],
                joining_requirements=record.joining_requirements,
                stipend_min=record.stipend_min,
                stipend_max=record.stipend_max,
                stipend_currency=record.stipend_currency,
                stipend_period=record.stipend_period,
                description_text=record.description_text,
                posted_at=record.posted_at,
                updated_at=record.updated_at or now,
                is_closed=False,
            )
            db.add(job)
            db.flush()
            occ.job_id = job.id
            is_new = True
    else:
        # Check if canonical hash exists
        c_hash = _canonical_hash(
            comp_name,
            record.title,
            record.location_text,
            source_name=record.source_name,
            external_job_id=record.external_job_id,
            original_posting_url=record.original_posting_url or record.apply_url,
        )
        existing_canonical = db.scalar(select(Job).where(Job.canonical_hash == c_hash))
        if existing_canonical is not None:
            job = existing_canonical
            # Add occurrence for this new source
            new_occ = JobOccurrence(
                job_id=job.id,
                source_id=source.id,
                external_job_id=record.external_job_id,
                apply_url=record.apply_url,
                original_posting_url=record.original_posting_url or record.apply_url,
            )
            db.add(new_occ)
            is_updated = True

        else:
            # Entirely new job
            location_val = (record.location_text or "unknown")[:120]
            job = Job(
                canonical_hash=c_hash,
                company_name=comp_name,
                title=record.title[:200],
                employment_type=emp_type,
                location_text=location_val,
                remote_scope=effective_remote_scope,
                department=(record.department or "")[:120] if record.department else None,
                work_arrangement=meta["work_arrangement"],
                country_eligibility=meta["country_eligibility"],
                internship_duration=meta["internship_duration"],
                joining_requirements=record.joining_requirements,
                stipend_min=record.stipend_min,
                stipend_max=record.stipend_max,
                stipend_currency=record.stipend_currency,
                stipend_period=record.stipend_period,
                description_text=record.description_text,
                posted_at=record.posted_at,
                updated_at=record.updated_at or now,
                is_closed=False,
            )
            db.add(job)
            db.flush()
            new_occ = JobOccurrence(
                job_id=job.id,
                source_id=source.id,
                external_job_id=record.external_job_id,
                apply_url=record.apply_url,
                original_posting_url=record.original_posting_url or record.apply_url,
            )

            db.add(new_occ)
            is_new = True

    # 5. Score matching if context or enc provided
    if ctx is not None:
        matching_service.score_job_with_context(db, ctx, job, flush=False)
    elif enc is not None:
        matching_service.score_job_for_profile(db, enc, job)

    return job, is_new, is_updated


def detect_and_close_missing_jobs(db: Session, source_id: int, active_external_ids: set[str]) -> int:
    """
    Detect jobs that are no longer listed after a successful complete board scan.
    Marks them is_closed=True, closed_at=now.
    Preserves candidate decisions and application history.
    """
    if not active_external_ids:
        # Do not close jobs if scan returned zero due to failure or empty response
        return 0

    now = datetime.now(UTC)
    # Find all occurrences for this source
    occs = db.scalars(
        select(JobOccurrence).where(JobOccurrence.source_id == source_id)
    ).all()

    closed_count = 0
    for occ in occs:
        if occ.external_job_id not in active_external_ids:
            job = db.get(Job, occ.job_id)
            if job and not job.is_closed:
                job.is_closed = True
                job.closed_at = now
                closed_count += 1
                logger.info("Marked closed job_id=%s ('%s' at %s) no longer present on source %s", job.id, job.title, job.company_name, source_id)

    if closed_count > 0:
        db.flush()
    return closed_count


def import_manual_job(db: Session, payload: ManualJobImport) -> JobOut:
    rec = NormalizedJobRecord(
        source_name=payload.source_name,
        board_identifier="manual",
        external_job_id=payload.external_job_id,
        company_name=payload.company_name,
        title=payload.title,
        apply_url=payload.apply_url,
        original_posting_url=payload.original_posting_url or payload.apply_url,
        description_text=payload.description_text,
        location_text=payload.location_text,
        remote_scope=payload.remote_scope,
        employment_type=payload.employment_type,
        department=payload.department,
        work_arrangement=payload.work_arrangement,
        country_eligibility=payload.country_eligibility,
        internship_duration=payload.internship_duration,
        joining_requirements=payload.joining_requirements,
        stipend_min=payload.stipend_min,
        stipend_max=payload.stipend_max,
        stipend_currency=payload.stipend_currency,
        stipend_period=payload.stipend_period,
        posted_at=payload.posted_at or datetime.now(UTC),
    )
    job, _, _ = ingest_job_record(db, rec)
    profile_service.record_audit(db, "JOB_IMPORTED", f"Imported job_id={job.id} from {payload.source_name}")
    db.flush()
    return JobOut(
        id=job.id,
        canonical_hash=job.canonical_hash,
        company_name=job.company_name,
        title=job.title,
        location_text=job.location_text,
        remote_scope=job.remote_scope,
        stipend_min=job.stipend_min,
        stipend_currency=job.stipend_currency,
        stipend_period=job.stipend_period,
    )


def enqueue_task(db: Session, task_type: str, payload_json: str = "{}") -> Task:
    task = Task(
        task_type=task_type,
        payload_json=payload_json,
        status="pending",
        retry_count=0,
        max_retries=3,
    )
    db.add(task)
    db.flush()
    return task


def claim_next_task(db: Session, worker_token: str = "worker-default", lease_seconds: int = 120) -> Task | None:
    """Claim a pending or expired task atomically with transactional locking and lease tracking."""
    now = datetime.now(UTC)
    stmt = (
        select(Task)
        .where(
            (Task.status == "pending")
            | (
                (Task.status == "running")
                & (Task.lease_expires_at.is_not(None))
                & (Task.lease_expires_at < now)
                & (Task.retry_count < Task.max_retries)
            )
        )
        .order_by(Task.id.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    task = db.scalar(stmt)
    if task is None:
        return None

    if task.status == "running":
        # Increment retry count on recovery from expired lease
        task.retry_count += 1

    task.status = "running"
    task.owner_token = worker_token
    task.heartbeat_at = now
    task.lease_expires_at = now + timedelta(seconds=lease_seconds)
    db.flush()
    return task


def renew_task_lease(db: Session, task_id: int, worker_token: str, extension_seconds: int = 120) -> bool:
    """Safe lease renewal with heartbeat update."""
    now = datetime.now(UTC)
    task = db.scalar(
        select(Task)
        .where(
            Task.id == task_id,
            Task.owner_token == worker_token,
            Task.status == "running",
        )
        .with_for_update()
    )
    if not task:
        return False
    task.heartbeat_at = now
    task.lease_expires_at = now + timedelta(seconds=extension_seconds)
    db.flush()
    return True


def fetch_greenhouse_board(board_token: str, timeout_s: float = 12.0) -> list[dict[str, str]]:
    """Read-only GET against Greenhouse public Job Board API with full content and metadata."""
    import httpx
    import html
    import re

    if not board_token.isalnum() and "-" not in board_token and "_" not in board_token:
        raise ValueError("Invalid Greenhouse board token")
    # ?content=true ensures complete job description HTML is returned
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    results: list[dict[str, str]] = []
    for item in data.get("jobs", []):
        raw_content = item.get("content", "") or ""
        clean_text = html.unescape(re.sub(r"<[^>]+>", " ", raw_content))
        clean_text = " ".join(clean_text.split())
        if not clean_text:
            clean_text = str(item.get("title", ""))
        
        # Parse posted/updated date
        posted_at = item.get("updated_at") or item.get("first_published") or ""

        apply_url_val = str(item.get("absolute_url", ""))
        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("title", "")),
                "location_text": str((item.get("location") or {}).get("name", "unknown")),
                "apply_url": apply_url_val,
                "original_posting_url": apply_url_val,
                "description_text": clean_text,
                "employment_type": str(item.get("employment_type") or ""),
                "posted_at": posted_at,
            }
        )

    return results


def fetch_lever_board(site: str, timeout_s: float = 12.0) -> list[dict[str, str]]:
    """Read-only GET against Lever public Postings API with full description and commitment metadata."""
    import httpx
    from datetime import datetime

    if not site.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid Lever site identifier")
    url = f"https://api.lever.co/v0/postings/{site}?mode=json"
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    
    results: list[dict[str, str]] = []
    for item in (data if isinstance(data, list) else []):
        cats = item.get("categories") or {}
        commitment = str(cats.get("commitment") or "")
        loc = str(cats.get("location") or "unknown")
        
        # Parse created timestamp (milliseconds)
        created_at_ms = item.get("createdAt")
        posted_str = ""
        if created_at_ms and isinstance(created_at_ms, (int, float)):
            try:
                posted_str = datetime.fromtimestamp(created_at_ms / 1000.0, tz=UTC).isoformat()
            except Exception:
                pass

        hosted_url = str(item.get("hostedUrl", ""))
        apply_url_val = str(item.get("applyUrl", "") or hosted_url)
        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("text", "")),
                "location_text": loc,
                "apply_url": apply_url_val,
                "original_posting_url": hosted_url,
                "description_text": str(item.get("descriptionPlain", "") or item.get("text", "")),
                "employment_type": commitment,
                "posted_at": posted_str,
            }
        )

    return results


def fetch_ashby_board(board_name: str, timeout_s: float = 12.0) -> list[dict[str, str]]:
    """Read-only GET against Ashby public Job Posting API with complete plain description and employmentType."""
    import httpx

    if not board_name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid Ashby board name")
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board_name}"
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    
    results: list[dict[str, str]] = []
    for item in data.get("jobs", []):
        job_url = str(item.get("jobUrl", ""))
        apply_url_val = str(item.get("applyUrl", "") or job_url)
        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("title", "")),
                "location_text": str(item.get("location", "unknown")),
                "apply_url": apply_url_val,
                "original_posting_url": job_url or apply_url_val,
                "description_text": str(item.get("descriptionPlain", "") or item.get("title", "")),
                "employment_type": str(item.get("employmentType") or ""),
                "posted_at": str(item.get("publishedAt") or ""),
            }
        )

    return results


def verify_ats_source(provider: str, board_identifier: str, timeout_s: float = 12.0) -> dict[str, object]:
    """Verify an ATS source via an actual public API request."""
    import httpx

    provider = provider.lower()
    if provider == "greenhouse":
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_identifier}/jobs"
        try:
            with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    jobs = resp.json().get("jobs", [])
                    return {"status": "verified", "count": len(jobs), "notes": f"Public Greenhouse board verified with {len(jobs)} vacancies"}
                elif resp.status_code == 404:
                    return {"status": "invalid", "count": 0, "notes": "Greenhouse board not found (404)"}
                else:
                    return {"status": "temporary_unavailable", "count": 0, "notes": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "temporary_unavailable", "count": 0, "notes": str(exc)[:250]}

    elif provider == "lever":
        url = f"https://api.lever.co/v0/postings/{board_identifier}?mode=json"
        try:
            with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    jobs = resp.json()
                    count = len(jobs) if isinstance(jobs, list) else 0
                    return {"status": "verified", "count": count, "notes": f"Public Lever board verified with {count} vacancies"}
                elif resp.status_code == 404:
                    return {"status": "invalid", "count": 0, "notes": "Lever board not found (404)"}
                else:
                    return {"status": "temporary_unavailable", "count": 0, "notes": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "temporary_unavailable", "count": 0, "notes": str(exc)[:250]}

    elif provider == "ashby":
        url = f"https://api.ashbyhq.com/posting-api/job-board/{board_identifier}"
        try:
            with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    jobs = resp.json().get("jobs", [])
                    return {"status": "verified", "count": len(jobs), "notes": f"Public Ashby board verified with {len(jobs)} vacancies"}
                elif resp.status_code == 404:
                    return {"status": "invalid", "count": 0, "notes": "Ashby board not found (404)"}
                else:
                    return {"status": "temporary_unavailable", "count": 0, "notes": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "temporary_unavailable", "count": 0, "notes": str(exc)[:250]}

    elif provider == "manual_watchlist":
        return {"status": "manual_only", "count": 0, "notes": "Manual watchlist company (requires direct portal checking)"}

    return {"status": "unverified", "count": 0, "notes": f"Unsupported provider {provider}"}
