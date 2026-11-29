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

        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("title", "")),
                "location_text": str((item.get("location") or {}).get("name", "unknown")),
                "apply_url": str(item.get("absolute_url", "")),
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

        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("text", "")),
                "location_text": loc,
                "apply_url": str(item.get("hostedUrl", "")),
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
        results.append(
            {
                "external_job_id": str(item.get("id", "")),
                "title": str(item.get("title", "")),
                "location_text": str(item.get("location", "unknown")),
                "apply_url": str(item.get("jobUrl", "") or item.get("applyUrl", "")),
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
