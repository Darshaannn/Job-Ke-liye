"""Lightweight in-process background worker and scheduler for periodic ATS discovery.
Uses PostgreSQL tasks table, bounded concurrency, and Asia/Kolkata timezone.
No external broker (Redis/Kafka) required.
"""

import asyncio
import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.db.session import get_session_factory
from app.models.discovery import Source, Task
from app.models.foundation import SystemSetting
from app.services import discovery_service

logger = logging.getLogger("careerpilot.scheduler")
IST = ZoneInfo("Asia/Kolkata")

_worker_task: asyncio.Task | None = None
_stop_event = asyncio.Event()


def is_discovery_active(db) -> bool:
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == "discovery_enabled"))
    return bool(s.value_bool) if s else False


def get_schedule_settings(db) -> dict:
    """Return scheduler config from system settings."""
    keys = ["discovery_enabled", "scheduler_frequency_hours", "scheduler_preferred_hour"]
    rows = {s.key: s for s in db.scalars(select(SystemSetting).where(SystemSetting.key.in_(keys))).all()}
    
    enabled = bool(rows["discovery_enabled"].value_bool) if "discovery_enabled" in rows else False
    freq = 6  # default every 6 hours
    preferred_hour = 9  # default 09:00 IST
    
    return {
        "enabled": enabled,
        "frequency_hours": freq,
        "preferred_hour": preferred_hour,
    }


async def run_discovery_scan_task(payload: dict) -> dict:
    """Execute a discovery scan for all enabled sources or specified sources."""
    from app.core.encryption import EncryptionService, OSKeyringAdapter
    from app.services import matching_service

    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
    session_factory = get_session_factory()

    total_scanned = 0
    total_retrieved = 0
    new_jobs = 0
    updated_jobs = 0
    duplicates_skipped = 0
    internships_count = 0
    matched_count = 0
    eligible_count = 0
    review_count = 0
    excluded_count = 0

    with session_factory() as db:
        if not is_discovery_active(db):
            logger.info("Discovery is disabled. Skipping scheduled scan.")
            return {"status": "skipped", "reason": "discovery_disabled"}

        sources = db.scalars(select(Source).where(Source.enabled == True)).all()
        for src in sources:
            if _stop_event.is_set():
                break

            ats_type = src.name.split(":")[0] if ":" in src.name else src.name
            token = src.board_identifier
            if not token or ats_type not in {"greenhouse", "lever", "ashby"}:
                continue

            try:
                if ats_type == "greenhouse":
                    jobs_data = discovery_service.fetch_greenhouse_board(token)
                elif ats_type == "lever":
                    jobs_data = discovery_service.fetch_lever_board(token)
                elif ats_type == "ashby":
                    jobs_data = discovery_service.fetch_ashby_board(token)
                else:
                    jobs_data = []

                total_scanned += 1
                total_retrieved += len(jobs_data)

                # Process each job
                for item in jobs_data:
                    title = item["title"]
                    title_lower = title.lower()
                    
                    # Whole-word internship classification
                    import re
                    is_intern = bool(re.search(r"\b(intern|internship|trainee|fellow|fellowship)\b", title_lower))
                    is_senior = bool(re.search(r"\b(manager|lead|director|senior|vp|executive|communications manager)\b", title_lower))
                    if is_intern:
                        internships_count += 1
                        emp_type = "internship"
                    elif is_senior:
                        emp_type = "full_time"
                    else:
                        emp_type = item.get("employment_type") or "unknown"

                    company_display = src.company_name or token.capitalize()
                    c_hash = discovery_service._canonical_hash(company_display, title, item.get("location_text", "unknown"))

                    existing_job = db.scalar(select(discovery_service.Job).where(discovery_service.Job.canonical_hash == c_hash))
                    if existing_job is None:
                        new_jobs += 1
                        job = discovery_service.Job(
                            canonical_hash=c_hash,
                            company_name=company_display,
                            title=title,
                            employment_type=emp_type,
                            location_text=item.get("location_text", "unknown"),
                            remote_scope="remote_india" if "remote" in item.get("location_text", "").lower() else "unknown",
                            description_text=item.get("description_text", title),
                        )
                        db.add(job)
                        db.flush()
                    else:
                        duplicates_skipped += 1
                        job = existing_job
                        if job.employment_type != emp_type:
                            job.employment_type = emp_type
                            updated_jobs += 1

                    # Occurrence
                    occ = db.scalar(
                        select(discovery_service.JobOccurrence).where(
                            discovery_service.JobOccurrence.source_id == src.id,
                            discovery_service.JobOccurrence.external_job_id == item["external_job_id"],
                        )
                    )
                    if occ is None:
                        occ = discovery_service.JobOccurrence(
                            job_id=job.id,
                            source_id=src.id,
                            external_job_id=item["external_job_id"],
                            apply_url=item.get("apply_url", ""),
                        )
                        db.add(occ)
                    else:
                        if item.get("apply_url") and occ.apply_url != item["apply_url"]:
                            occ.apply_url = item["apply_url"]

                    # Automatically score and match
                    match_res = matching_service.score_job_for_profile(db, enc, job)
                    matched_count += 1
                    if match_res.eligibility_status == matching_service.EligibilityStatus.ELIGIBLE:
                        eligible_count += 1
                    elif match_res.eligibility_status == matching_service.EligibilityStatus.REVIEW:
                        review_count += 1
                    else:
                        excluded_count += 1

                src.last_success_at = datetime.now(IST)
                db.commit()
            except Exception as e:
                logger.warning(f"Error scanning source {src.name}: {e}")
                db.rollback()

    return {
        "status": "completed",
        "companies_scanned": total_scanned,
        "jobs_retrieved": total_retrieved,
        "new_jobs": new_jobs,
        "updated_jobs": updated_jobs,
        "duplicates_skipped": duplicates_skipped,
        "internships_count": internships_count,
        "matched_count": matched_count,
        "eligible_count": eligible_count,
        "review_count": review_count,
        "excluded_count": excluded_count,
    }


async def background_worker_loop():
    """Background worker that claims pending tasks from PostgreSQL queue."""
    logger.info("Background worker loop started.")
    session_factory = get_session_factory()

    while not _stop_event.is_set():
        try:
            with session_factory() as db:
                task = discovery_service.claim_next_task(db, lease_seconds=120)
                if task:
                    task_id = task.id
                    task_type = task.task_type
                    payload = json.loads(task.payload_json or "{}")
                    db.commit()

                    logger.info(f"Worker picked up task {task_id} ({task_type})")
                    try:
                        if task_type == "discovery_scan":
                            result = await run_discovery_scan_task(payload)
                        else:
                            result = {"status": "ignored", "detail": f"unknown task type {task_type}"}

                        with session_factory() as db2:
                            t = db2.get(Task, task_id)
                            if t:
                                t.status = "completed"
                                t.payload_json = json.dumps({"payload": payload, "result": result})
                                db2.commit()
                    except Exception as exc:
                        logger.exception(f"Task {task_id} failed: {exc}")
                        with session_factory() as db2:
                            t = db2.get(Task, task_id)
                            if t:
                                t.status = "failed"
                                db2.commit()
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Error in background worker loop: {e}")
            await asyncio.sleep(10)


def start_scheduler():
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _stop_event.clear()
        _worker_task = asyncio.create_task(background_worker_loop())
        logger.info("Scheduler task spawned.")


def stop_scheduler():
    global _worker_task
    _stop_event.set()
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        logger.info("Scheduler task stopped.")
