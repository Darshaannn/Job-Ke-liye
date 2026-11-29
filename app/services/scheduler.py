"""Lightweight in-process background worker and scheduler for periodic ATS discovery.
Uses PostgreSQL tasks table, bounded concurrency, and Asia/Kolkata timezone.
No external broker (Redis/Kafka) required.
"""

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select, update
from app.db.session import get_session_factory
from app.models.discovery import JobOccurrence, Source, Task
from app.models.events import PersistedEvent
from app.models.foundation import SystemSetting
from app.models.matching import Job
from app.models.outreach import Company
from app.services import discovery_service, profile_service

logger = logging.getLogger("careerpilot.scheduler")
IST = ZoneInfo("Asia/Kolkata")

_worker_task: asyncio.Task | None = None
_stop_event = asyncio.Event()
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cp-worker")


def is_discovery_active(db) -> bool:
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == "discovery_enabled"))
    return bool(s.value_bool) if s else False


def execute_discovery_scan_sync(task_id: int) -> dict:
    """Bounded, synchronous worker executed in a background thread."""
    from app.core.encryption import EncryptionService, OSKeyringAdapter
    from app.services import matching_service

    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
    session_factory = get_session_factory()

    total_scanned = 0
    total_retrieved = 0
    total_new = 0
    total_duplicates = 0
    total_internships = 0
    total_eligible = 0
    total_review = 0
    total_excluded = 0

    with session_factory() as db:
        task = db.get(Task, task_id)
        if not task:
            return {"status": "error", "message": "Task not found"}

        if not is_discovery_active(db):
            task.status = "cancelled"
            task.payload_json = json.dumps({"reason": "discovery_disabled"})
            db.commit()
            return {"status": "skipped", "reason": "discovery_disabled"}

        task.status = "running"
        db.commit()

        # Build reusable matching context once for entire scan batch
        ctx = matching_service.build_candidate_match_context(db, enc)
        sources = db.scalars(select(Source).where(Source.enabled == True)).all()

        for src in sources:
            # Check for cancellation before each source
            with session_factory() as check_db:
                curr_task = check_db.get(Task, task_id)
                if not is_discovery_active(check_db) or (curr_task and curr_task.status in {"cancelling", "cancelled"}):
                    if curr_task:
                        curr_task.status = "cancelled"
                        check_db.commit()
                    logger.info("Discovery task %s cancelled by user.", task_id)
                    return {"status": "cancelled", "scanned": total_scanned}

            ats_type = src.name.split(":")[0] if ":" in src.name else src.name
            token = src.board_identifier
            if not token or ats_type not in {"greenhouse", "lever", "ashby"}:
                continue

            try:
                # Bounded HTTP fetch outside of DB transaction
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

                # Process batch of jobs in a clean transaction
                with session_factory() as batch_db:
                    comp_name = src.company_name or token.capitalize()
                    
                    # Ensure company record exists
                    comp_row = batch_db.scalar(select(Company).where(Company.name == comp_name))
                    if comp_row is None:
                        batch_db.add(
                            Company(
                                name=comp_name,
                                official_domain=f"{token.lower()}.com",
                                careers_url=src.careers_url or f"https://{token.lower()}.com/careers",
                                verification_status="verified",
                                evidence_summary=f"Automated ATS source: {src.name} (board: {token})",
                            )
                        )

                    for item in jobs_data:
                        title = item["title"]
                        title_lower = title.lower()

                        import re
                        is_intern = bool(re.search(r"\b(intern|internship|trainee|fellow|fellowship)\b", title_lower))
                        is_senior = bool(re.search(r"\b(manager|lead|director|senior|vp|executive|communications manager)\b", title_lower))
                        if is_intern:
                            total_internships += 1
                            emp_type = "internship"
                        elif is_senior:
                            emp_type = "full_time"
                        else:
                            emp_type = item.get("employment_type") or "unknown"

                        # Find existing job using indexed occurrences to prevent false collisions
                        existing_job = batch_db.scalar(
                            select(Job).join(JobOccurrence).where(
                                JobOccurrence.source_id == src.id,
                                JobOccurrence.external_job_id == item["external_job_id"],
                            )
                        )

                        if existing_job is not None:
                            total_duplicates += 1
                            job = existing_job
                            job.employment_type = emp_type
                            job.location_text = item["location_text"]
                            if len(item["description_text"]) > len(job.description_text or ""):
                                job.description_text = item["description_text"]
                        else:
                            total_new += 1
                            c_hash = discovery_service._canonical_hash(comp_name, title, item.get("location_text", "unknown"))
                            job = Job(
                                canonical_hash=c_hash,
                                company_name=comp_name,
                                title=title,
                                employment_type=emp_type,
                                location_text=item.get("location_text", "unknown"),
                                remote_scope="remote_india" if "remote" in item.get("location_text", "").lower() else "unknown",
                                description_text=item.get("description_text", title),
                            )
                            batch_db.add(job)
                            batch_db.flush()

                            occ = JobOccurrence(
                                job_id=job.id,
                                source_id=src.id,
                                external_job_id=item["external_job_id"],
                                apply_url=item.get("apply_url", ""),
                            )
                            batch_db.add(occ)

                        # Match scoring with fast-fail cache
                        match_res = matching_service.score_job_with_context(batch_db, ctx, job, flush=False)
                        if match_res.eligibility_status.value == "eligible":
                            total_eligible += 1
                        elif match_res.eligibility_status.value == "review":
                            total_review += 1
                        else:
                            total_excluded += 1

                    # Update source success timestamp and task progress
                    src_to_upd = batch_db.get(Source, src.id)
                    if src_to_upd:
                        src_to_upd.last_success_at = datetime.now(UTC)

                    t_to_upd = batch_db.get(Task, task_id)
                    if t_to_upd:
                        t_to_upd.payload_json = json.dumps({
                            "scanned": total_scanned,
                            "total_sources": len(sources),
                            "total_retrieved": total_retrieved,
                            "total_internships": total_internships,
                            "total_eligible": total_eligible,
                            "total_review": total_review,
                            "total_excluded": total_excluded,
                            "total_new": total_new,
                            "total_duplicates": total_duplicates,
                        })

                    # Emit progress event for UI SSE listeners
                    batch_db.add(
                        PersistedEvent(
                            event_type="DISCOVERY_PROGRESS",
                            summary=f"Scanned {comp_name} ({total_scanned}/{len(sources)}): {len(jobs_data)} jobs retrieved",
                        )
                    )
                    batch_db.commit()

            except Exception as exc:
                logger.warning("Error scanning source %s: %s", src.name, exc)

        # Mark task completed
        with session_factory() as fin_db:
            fin_task = fin_db.get(Task, task_id)
            if fin_task and fin_task.status not in {"cancelled", "failed"}:
                fin_task.status = "completed"
                result_data = {
                    "scanned": total_scanned,
                    "total_sources": len(sources),
                    "total_retrieved": total_retrieved,
                    "total_internships": total_internships,
                    "total_eligible": total_eligible,
                    "total_review": total_review,
                    "total_excluded": total_excluded,
                    "total_new": total_new,
                    "total_duplicates": total_duplicates,
                }
                fin_task.payload_json = json.dumps(result_data)
                fin_db.add(
                    PersistedEvent(
                        event_type="DISCOVERY_COMPLETED",
                        summary=f"Discovery completed: {total_scanned} companies scanned, {total_internships} internships found",
                    )
                )
                fin_db.commit()
                return result_data

    return {"status": "completed", "scanned": total_scanned}


async def background_worker_loop():
    """Background worker loop claiming queued background tasks."""
    logger.info("Background worker loop started.")
    session_factory = get_session_factory()
    loop = asyncio.get_running_loop()

    while not _stop_event.is_set():
        try:
            with session_factory() as db:
                task = discovery_service.claim_next_task(db, lease_seconds=300)
                if task:
                    task_id = task.id
                    task_type = task.task_type
                    db.commit()

                    logger.info("Worker claimed task %s (%s)", task_id, task_type)
                    if task_type == "discovery_scan":
                        # Offload to bounded thread pool so FastAPI loop remains responsive
                        await loop.run_in_executor(_executor, execute_discovery_scan_sync, task_id)
                    elif task_type == "rescore_matches":
                        from app.core.encryption import EncryptionService, OSKeyringAdapter
                        from app.services import matching_service
                        enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
                        with session_factory() as s_db:
                            ctx = matching_service.build_candidate_match_context(s_db, enc)
                            jobs = s_db.query(Job).all()
                            for j in jobs:
                                matching_service.score_job_with_context(s_db, ctx, j, flush=False)
                            s_db.commit()
                        with session_factory() as s_db2:
                            t = s_db2.get(Task, task_id)
                            if t:
                                t.status = "completed"
                                s_db2.commit()
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error in background worker loop: %s", e)
            await asyncio.sleep(5)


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
