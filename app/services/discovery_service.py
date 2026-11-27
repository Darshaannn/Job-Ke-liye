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
