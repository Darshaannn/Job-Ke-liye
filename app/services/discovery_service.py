import hashlib
from datetime import UTC, datetime, timedelta
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.discovery import JobOccurrence, Source, Task
from app.models.matching import Job
from app.services import profile_service


class ManualJobImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str = Field(default="manual", max_length=64)
    external_job_id: str = Field(min_length=1, max_length=120)
    company_name: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    employment_type: str = Field(default="internship", max_length=32)
    location_text: str = Field(default="unknown", max_length=120)
    remote_scope: str = Field(default="unknown", max_length=32)
    stipend_min: int | None = None
    stipend_currency: str | None = None
    stipend_period: str = "unknown"
    description_text: str = Field(min_length=1, max_length=20000)
    apply_url: str = Field(default="", max_length=500)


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


def _canonical_hash(company: str, title: str, location: str) -> str:
    raw = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def import_manual_job(db: Session, payload: ManualJobImport) -> JobOut:
    source = db.scalar(select(Source).where(Source.name == payload.source_name))
    if source is None:
        source = Source(name=payload.source_name, board_identifier="", enabled=True)
        db.add(source)
        db.flush()

    c_hash = _canonical_hash(payload.company_name, payload.title, payload.location_text)
    job = db.scalar(select(Job).where(Job.canonical_hash == c_hash))
    if job is None:
        job = Job(
            canonical_hash=c_hash,
            company_name=payload.company_name,
            title=payload.title,
            employment_type=payload.employment_type,
            location_text=payload.location_text,
            remote_scope=payload.remote_scope,
            stipend_min=payload.stipend_min,
            stipend_currency=payload.stipend_currency,
            stipend_period=payload.stipend_period,
            description_text=payload.description_text,
        )
        db.add(job)
        db.flush()

    occ = db.scalar(
        select(JobOccurrence).where(
            JobOccurrence.source_id == source.id,
            JobOccurrence.external_job_id == payload.external_job_id,
        )
    )
    if occ is None:
        occ = JobOccurrence(
            job_id=job.id,
            source_id=source.id,
            external_job_id=payload.external_job_id,
            apply_url=payload.apply_url,
        )
        db.add(occ)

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
    task = Task(task_type=task_type, payload_json=payload_json, status="pending")
    db.add(task)
    db.flush()
    return task


def claim_next_task(db: Session, lease_seconds: int = 60) -> Task | None:
    now = datetime.now(UTC)
    task = db.scalar(
        select(Task)
        .where(
            (Task.status == "pending")
            | ((Task.status == "running") & (Task.lease_expires_at < now))
        )
        .order_by(Task.id.asc())
        .limit(1)
    )
    if task is None:
        return None
    task.status = "running"
    task.lease_expires_at = now + timedelta(seconds=lease_seconds)
    db.flush()
    return task


def fetch_greenhouse_board(board_token: str, timeout_s: float = 10.0) -> list[dict[str, str]]:
    """Read-only GET against Greenhouse public Job Board API (no redirects, HTTPS only)."""
    import httpx

    if not board_token.isalnum() and "-" not in board_token and "_" not in board_token:
        raise ValueError("Invalid Greenhouse board token")
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    results: list[dict[str, str]] = []
    for item in data.get("jobs", []):
        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("title", "")),
                "location_text": str((item.get("location") or {}).get("name", "unknown")),
                "apply_url": str(item.get("absolute_url", "")),
                "description_text": str(item.get("content", "") or item.get("title", "")),
            }
        )
    return results


def fetch_lever_board(site: str, timeout_s: float = 10.0) -> list[dict[str, str]]:
    """Read-only GET against Lever public Postings API (no redirects, HTTPS only)."""
    import httpx

    if not site.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid Lever site identifier")
    url = f"https://api.lever.co/v0/postings/{site}?mode=json"
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    return [
        {
            "external_job_id": str(item.get("id", "")),
            "title": str(item.get("text", "")),
            "location_text": str((item.get("categories") or {}).get("location", "unknown")),
            "apply_url": str(item.get("hostedUrl", "")),
            "description_text": str(item.get("descriptionPlain", "") or item.get("text", "")),
        }
        for item in (data if isinstance(data, list) else [])
    ]


def fetch_ashby_board(board_name: str, timeout_s: float = 10.0) -> list[dict[str, str]]:
    """Read-only GET against Ashby public Job Posting API (no redirects, HTTPS only)."""
    import httpx

    if not board_name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid Ashby board name")
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board_name}"
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    return [
        {
            "external_job_id": str(item.get("id", "")),
            "title": str(item.get("title", "")),
            "location_text": str(item.get("location", "unknown")),
            "apply_url": str(item.get("jobUrl", "")),
            "description_text": str(item.get("descriptionPlain", "") or item.get("title", "")),
        }
        for item in data.get("jobs", [])
    ]
