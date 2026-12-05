"""Lightweight in-process background worker and scheduler for periodic ATS discovery.
Uses PostgreSQL tasks table, bounded concurrency, and Asia/Kolkata timezone.
No external broker (Redis/Kafka) required.
"""

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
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
    """Legacy company-first ATS scan is retired. Cancel immediately without scanning."""
    session_factory = get_session_factory()
    with session_factory() as db:
        task = db.get(Task, task_id)
        if not task:
            return {"status": "error", "message": "Task not found"}
        task.status = "cancelled"
        task.payload_json = json.dumps({"reason": "legacy_ats_retired"})
        db.commit()
    return {"status": "cancelled", "reason": "legacy_ats_retired"}


def _retired_execute_discovery_scan_sync_unused(task_id: int) -> dict:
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

                # Process batch of jobs through unified ingestion in a clean transaction
                active_ext_ids: set[str] = set()
                comp_name = src.company_name or token.capitalize()

                with session_factory() as batch_db:
                    for item in jobs_data:
                        ext_id = str(item["external_job_id"])
                        active_ext_ids.add(ext_id)

                        # Parse posted date if valid iso
                        p_date = None
                        raw_date = item.get("posted_at")
                        if raw_date:
                            try:
                                p_date = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                            except Exception:
                                p_date = None

                        norm_rec = discovery_service.NormalizedJobRecord(
                            source_id=src.id,
                            source_name=src.name,
                            board_identifier=token,
                            external_job_id=ext_id,
                            company_name=comp_name,
                            title=item["title"],
                            apply_url=item.get("apply_url", ""),
                            original_posting_url=item.get("original_posting_url", item.get("apply_url", "")),
                            description_text=item.get("description_text", item["title"]),

                            location_text=item.get("location_text", "unknown"),
                            remote_scope="unknown",
                            employment_type=item.get("employment_type", ""),
                            department=item.get("department"),
                            posted_at=p_date,
                        )

                        job, is_new, is_upd = discovery_service.ingest_job_record(
                            batch_db, norm_rec, ctx=ctx
                        )

                        if is_new:
                            total_new += 1
                        else:
                            total_duplicates += 1

                        if job.employment_type == "internship":
                            total_internships += 1

                        # Query match score stats for dashboard aggregation
                        m_row = batch_db.scalar(
                            select(matching_service.Match).where(
                                matching_service.Match.job_id == job.id,
                                matching_service.Match.owner_id == ctx.owner_id,
                            )
                        )
                        if m_row:
                            if m_row.eligibility_status == "eligible":
                                total_eligible += 1
                            elif m_row.eligibility_status == "review":
                                total_review += 1
                            else:
                                total_excluded += 1

                    # Detect and mark jobs that were closed / removed from this source board
                    discovery_service.detect_and_close_missing_jobs(batch_db, src.id, active_ext_ids)

                    # Update source success timestamp and task progress + renew worker lease
                    src_to_upd = batch_db.get(Source, src.id)
                    if src_to_upd:
                        src_to_upd.last_success_at = datetime.now(UTC)
                        src_to_upd.last_vacancy_count = len(jobs_data)

                    t_to_upd = batch_db.get(Task, task_id)
                    if t_to_upd:
                        now_utc = datetime.now(UTC)
                        t_to_upd.heartbeat_at = now_utc
                        t_to_upd.lease_expires_at = now_utc + timedelta(seconds=300)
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
                            summary=f"Scanned {src.name} ({total_scanned}/{len(sources)})",
                            task_id=task_id,
                            source=src.name,
                            outcome="in_progress",
                            sanitized_details=json.dumps({
                                "scanned": total_scanned,
                                "total_sources": len(sources),
                            }),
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


def execute_rescore_matches_sync(task_id: int) -> dict:
    """Execute match rescoring off the FastAPI event loop in batches.
    Skips unchanged/closed jobs when possible and checks for task cancellation.
    """
    logger.info("Executing background rescore task %s in worker thread pool", task_id)
    session_factory = get_session_factory()
    from app.core.encryption import EncryptionService, OSKeyringAdapter
    from app.services import matching_service

    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)

    with session_factory() as init_db:
        ctx = matching_service.build_candidate_match_context(init_db, enc)
        task = init_db.get(Task, task_id)
        if task and task.status in {"cancelling", "cancelled"}:
            return {"status": "cancelled"}

    batch_size = 50
    offset = 0
    total_rescored = 0

    while True:
        with session_factory() as check_db:
            t = check_db.get(Task, task_id)
            if t and t.status in {"cancelling", "cancelled"}:
                logger.info("Rescore task %s cancelled by user", task_id)
                return {"status": "cancelled", "rescored": total_rescored}

        with session_factory() as batch_db:
            jobs = batch_db.scalars(
                select(Job).where(Job.is_closed == False).order_by(Job.id.asc()).offset(offset).limit(batch_size)
            ).all()

            if not jobs:
                break

            for j in jobs:
                matching_service.score_job_with_context(batch_db, ctx, j, flush=False)
                total_rescored += 1

            # Renew lease heartbeat for rescore batch
            t_b = batch_db.get(Task, task_id)
            if t_b:
                now_u = datetime.now(UTC)
                t_b.heartbeat_at = now_u
                t_b.lease_expires_at = now_u + timedelta(seconds=180)

            batch_db.commit()
            offset += batch_size

    with session_factory() as fin_db:
        t_fin = fin_db.get(Task, task_id)
        if t_fin and t_fin.status not in {"cancelled", "failed"}:
            t_fin.status = "completed"
            t_fin.payload_json = json.dumps({"rescored": total_rescored})
            fin_db.commit()

    logger.info("Rescore task %s completed (%d jobs scored)", task_id, total_rescored)
    return {"status": "completed", "rescored": total_rescored}


def execute_platform_search_sync(task_id: int) -> dict:
    """Execute platform-first internship discovery for ONLY the selected platforms."""
    from app.core.encryption import EncryptionService, OSKeyringAdapter
    from app.models.discovery import Platform
    from app.services import email_service, matching_service, platform_service

    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
    session_factory = get_session_factory()

    with session_factory() as db:
        task = db.get(Task, task_id)
        if not task:
            return {"status": "error", "message": "Task not found"}

        raw_payload = json.loads(task.payload_json or "{}")
        payload = raw_payload.get("request", raw_payload)
        selected_platforms: list[str] = payload.get("platform_ids", [])
        retrieval_methods: list[str] = [
            m for m in (payload.get("retrieval_methods") or ["web_search"]) if m != "email_alerts"
        ] or ["web_search"]
        lookback_days: int = int(payload.get("lookback_days", 7) or 7)
        label_ids: list[str] | None = payload.get("label_ids")

        if not is_discovery_active(db):
            task.status = "cancelled"
            task.payload_json = json.dumps({**payload, "reason": "discovery_disabled"})
            db.commit()
            return {"status": "skipped", "reason": "discovery_disabled"}

        task.status = "running"
        db.commit()

        gmail_connected = platform_service.get_gmail_connection_state(db) == "connected"
        ctx = matching_service.build_candidate_match_context(db, enc)

        progress: dict = {
            "platform_ids": selected_platforms,
            "current_platform": None,
            "retrieval_method": None,
            "platforms_completed": [],
            "genuine_listings_retrieved": 0,
            "duplicates": 0,
            "relevant_internships": 0,
            "recommended": 0,
            "needs_review": 0,
            "excluded": 0,
            "blocked_platforms": [],
            "errors": [],
        }

        for pid in selected_platforms:
            with session_factory() as check_db:
                curr_task = check_db.get(Task, task_id)
                if not is_discovery_active(check_db) or (curr_task and curr_task.status in {"cancelling", "cancelled"}):
                    if curr_task:
                        curr_task.status = "cancelled"
                        check_db.commit()
                    return {"status": "cancelled", **progress}

            plat = db.scalar(select(Platform).where(Platform.platform_id == pid))
            if not plat:
                progress["errors"].append(f"Unknown platform: {pid}")
                continue

            now = datetime.now(UTC)
            plat.last_attempted_search = now
            progress["current_platform"] = pid

            if "email_alerts" in retrieval_methods:
                progress["retrieval_method"] = "email_alerts"
                if not gmail_connected:
                    msg = f"{plat.name}: Gmail read-only authorization required for automated alert sync."
                    plat.last_failure_reason = msg
                    progress["blocked_platforms"].append({"platform_id": pid, "reason": msg})
                else:
                    try:
                        sync_res = email_service.sync_gmail_job_alerts(
                            db, [pid], lookback_days=lookback_days, label_ids=label_ids
                        )
                        raw_batches = sync_res.get("message_batches", []) if isinstance(sync_res, dict) else []
                        batches = raw_batches if isinstance(raw_batches, list) else []
                        raw_meta = sync_res.get("sync_state_meta", {}) if isinstance(sync_res, dict) else {}
                        sync_meta = raw_meta.get(pid, {}) if isinstance(raw_meta, dict) else {}
                        sync_errors = sync_res.get("errors", []) if isinstance(sync_res, dict) else []
                        if isinstance(sync_errors, list):
                            for se in sync_errors:
                                if se not in progress["errors"]:
                                    progress["errors"].append(str(se))
                        pid_failed = bool(sync_meta.get("failed", False)) or bool(sync_errors)

                        for batch in batches:
                            if not isinstance(batch, dict):
                                continue
                            try:
                                with db.begin_nested():
                                    raw_vacs = batch.get("vacancies", [])
                                    for alert in (raw_vacs if isinstance(raw_vacs, list) else []):
                                        rec = discovery_service.convert_parsed_vacancy_to_normalized_record(alert)
                                        if rec is None:
                                            continue
                                        job, is_new = discovery_service.ingest_normalized_job(
                                            db, rec, source_platform=pid, retrieval_method="email_alerts"
                                        )
                                        if is_new:
                                            progress["genuine_listings_retrieved"] += 1
                                            if job.employment_type == "internship":
                                                plat.genuine_internships_retrieved += 1
                                            match_res = matching_service.score_job_for_profile(db, enc, job)
                                            if match_res.eligibility_status.value == "eligible":
                                                progress["recommended"] += 1
                                                progress["relevant_internships"] += 1
                                                plat.relevant_matches_count += 1
                                            elif match_res.eligibility_status.value == "review":
                                                progress["needs_review"] += 1
                                                progress["relevant_internships"] += 1
                                                plat.relevant_matches_count += 1
                                            else:
                                                progress["excluded"] += 1
                                        else:
                                            progress["duplicates"] += 1
                                    email_service.mark_gmail_message_processed(
                                        db,
                                        account_email=str(batch.get("account_email", "")),
                                        platform_id=pid,
                                        gmail_message_id=str(batch.get("message_id", "")),
                                        gmail_thread_id=str(batch.get("thread_id", "") or ""),
                                        received_at=batch.get("received_at"),
                                    )
                            except Exception as msg_exc:
                                pid_failed = True
                                progress["errors"].append(f"{pid} message {batch.get('message_id')} ingestion failed: {msg_exc}")

                        if sync_meta.get("sync_state_id"):
                            email_service.finalize_gmail_sync_state(
                                db,
                                sync_state_id=int(sync_meta["sync_state_id"]),
                                next_page_token=sync_meta.get("next_page_token"),
                                checkpoint_ts=int(sync_meta.get("checkpoint_ts") or 0),
                                failed=pid_failed,
                                error_msg=sync_meta.get("error"),
                            )
                        has_more_pages = bool(sync_meta.get("next_page_token"))
                        if has_more_pages:
                            progress["has_more_pages"] = True
                        if not pid_failed and not has_more_pages:
                            plat.last_successful_search = now
                            plat.last_failure_reason = None
                        elif pid_failed:
                            plat.last_failure_reason = sync_meta.get("error") or "Partial ingestion failure"
                    except Exception as exc:
                        err_msg = f"{plat.name} alert sync error: {exc}"
                        plat.last_failure_reason = err_msg
                        progress["errors"].append(err_msg)

            if "web_search" in retrieval_methods:
                from app.services import web_search_service
                progress["retrieval_method"] = "web_search"
                prefs = profile_service.read_preferences(db, enc)
                domains = [str(d) for d in (getattr(prefs, "preferred_domains", None) or [])]
                locations = [str(loc) for loc in prefs.allowed_locations]
                ws_res = web_search_service.search_platform_vacancies(db, pid, domains, locations, max_queries=2, request_id=f"task-{task.id}", days=lookback_days)
                progress["queries_executed"] = progress.get("queries_executed", 0) + int(str(ws_res.get("queries_executed") or 0))
                progress["credits_consumed"] = progress.get("credits_consumed", 0) + int(str(ws_res.get("credits_consumed") or 0))
                progress["results_retrieved"] = progress.get("results_retrieved", 0) + int(str(ws_res.get("results_retrieved") or 0))

                if ws_res.get("status") == "blocked":
                    msg = str(ws_res.get("error") or f"{plat.name}: Web search unavailable.")
                    plat.last_failure_reason = msg
                    progress["blocked_platforms"].append({"platform_id": pid, "reason": msg})
                else:
                    if ws_res.get("error"):
                        progress["errors"].append(str(ws_res["error"]))
                    raw_vacs = ws_res.get("vacancies", [])
                    for item in (raw_vacs if isinstance(raw_vacs, list) else []):
                        pv = item.get("vacancy") if isinstance(item, dict) else None
                        ver_status = str(item.get("verification_status", "needs_verification")) if isinstance(item, dict) else "needs_verification"
                        rec = discovery_service.convert_parsed_vacancy_to_normalized_record(pv)
                        if rec is None:
                            continue
                        progress["valid_vacancies"] = progress.get("valid_vacancies", 0) + 1
                        if ver_status == "verified_open":
                            progress["verified_open"] = progress.get("verified_open", 0) + 1
                        else:
                            progress["needs_verification"] = progress.get("needs_verification", 0) + 1
                        job, is_new = discovery_service.ingest_normalized_job(
                            db, rec, source_platform=pid, retrieval_method="web_search"
                        )
                        prev_ver = job.verification_status
                        job.verification_status = ver_status
                        if pv and hasattr(pv, "evidence") and pv.evidence:
                            job.source_evidence = "; ".join(pv.evidence)
                        if not is_new and prev_ver != ver_status:
                            matching_service.score_job_for_profile(db, enc, job)
                        if is_new:
                            progress["genuine_listings_retrieved"] += 1
                            if job.employment_type == "internship":
                                plat.genuine_internships_retrieved += 1
                            match_res = matching_service.score_job_for_profile(db, enc, job)
                            if match_res.eligibility_status.value == "eligible":
                                progress["recommended"] += 1
                                progress["relevant_internships"] += 1
                                plat.relevant_matches_count += 1
                            elif match_res.eligibility_status.value == "review":
                                progress["needs_review"] += 1
                                progress["relevant_internships"] += 1
                                plat.relevant_matches_count += 1
                            else:
                                progress["excluded"] += 1
                        else:
                            progress["duplicates"] += 1
                    if not ws_res.get("error"):
                        plat.last_successful_search = now
                        plat.last_failure_reason = None

            if "authorized_search" in retrieval_methods:
                progress["retrieval_method"] = "authorized_search"
                # No free documented public search API exists for these platforms
                progress["blocked_platforms"].append({
                    "platform_id": pid,
                    "reason": f"{plat.name}: Direct automated search API unavailable without paid/restricted access. Use Assisted Search or Email Alerts.",
                })

            progress["platforms_completed"].append(pid)
            task.payload_json = json.dumps({"request": payload, "progress": progress})
            db.commit()

        progress["current_platform"] = None
        if len(progress["blocked_platforms"]) == len(selected_platforms) and selected_platforms:
            task.status = "blocked"
            progress["outcome"] = "blocked"
        elif progress["errors"] and progress["genuine_listings_retrieved"] == 0:
            task.status = "failed"
            progress["outcome"] = "failed"
        elif progress["errors"] or progress.get("has_more_pages"):
            task.status = "partial"
            progress["outcome"] = "partial"
        elif progress["genuine_listings_retrieved"] == 0:
            task.status = "completed"
            progress["outcome"] = "completed_no_results"
        else:
            task.status = "completed"
            progress["outcome"] = "completed"
        task.payload_json = json.dumps({"request": payload, "progress": progress})
        db.commit()
        return {"status": task.status, **progress}


async def background_worker_loop():
    """Background worker loop claiming queued background tasks and checking periodic schedules."""
    logger.info("Background worker loop started.")
    session_factory = get_session_factory()
    loop = asyncio.get_running_loop()
    worker_token = f"worker-{asyncio.current_task().get_name() if asyncio.current_task() else 'bg'}"
    last_periodic_check = datetime.now(UTC)

    while not _stop_event.is_set():
        try:
            # 1. Periodic discovery check every ~30 seconds
            now = datetime.now(UTC)
            if (now - last_periodic_check).total_seconds() >= 30:
                last_periodic_check = now
                with session_factory() as s_db:
                    check_and_trigger_scheduled_discovery(s_db)

            # 2. Claim next available background task atomically
            with session_factory() as db:
                task = discovery_service.claim_next_task(db, worker_token=worker_token, lease_seconds=300)
                if task:
                    task_id = task.id
                    task_type = task.task_type
                    db.commit()

                    logger.info("Worker %s claimed task %s (%s)", worker_token, task_id, task_type)
                    if task_type == "discovery_scan":
                        # Offload to bounded thread pool so FastAPI loop remains responsive
                        await loop.run_in_executor(_executor, execute_discovery_scan_sync, task_id)
                    elif task_type == "platform_search":
                        await loop.run_in_executor(_executor, execute_platform_search_sync, task_id)
                    elif task_type == "rescore_matches":
                        # Offload rescoring to worker thread pool in controlled batches
                        await loop.run_in_executor(_executor, execute_rescore_matches_sync, task_id)
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error in background worker loop: %s", e)
            await asyncio.sleep(5)


def check_and_trigger_scheduled_discovery(db) -> bool:
    """Checks whether periodic scheduled discovery is enabled and due."""
    from app.models.foundation import SystemSetting
    from zoneinfo import ZoneInfo
    ist_tz = ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(ist_tz)

    enabled_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "scheduled_discovery_enabled"))
    is_sched_enabled = bool(enabled_row.value_bool) if enabled_row else False
    if not is_sched_enabled:
        return False

    freq_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "scheduled_discovery_frequency"))
    freq = freq_row.value_text if freq_row and freq_row.value_text else "daily"  # daily, twice_daily, hourly

    last_run_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "last_scheduled_discovery_at"))
    last_run_dt = None
    if last_run_row and last_run_row.value_text:
        try:
            last_run_dt = datetime.fromisoformat(last_run_row.value_text)
        except Exception:
            last_run_dt = None

    due = False
    if not last_run_dt:
        due = True
    else:
        diff_hours = (datetime.now(UTC) - last_run_dt).total_seconds() / 3600.0
        if freq == "hourly" and diff_hours >= 1.0:
            due = True
        elif freq == "twice_daily" and diff_hours >= 12.0:
            due = True
        elif freq == "daily" and diff_hours >= 24.0:
            due = True

    if not due:
        return False

    # Prevent overlapping active tasks
    active_task = db.scalar(
        select(Task).where(
            Task.task_type == "platform_search",
            Task.status.in_(["pending", "running"]),
        )
    )
    if active_task:
        return False

    # Trigger scheduled platform-first discovery task for enabled platforms only
    from app.services import platform_service
    plats = platform_service.ensure_platforms_seeded(db)
    enabled_ids = [p.platform_id for p in plats if p.enabled]
    if not enabled_ids:
        return False

    mode_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "automation_mode"))
    automation_mode = mode_row.value_text if mode_row and mode_row.value_text in {"discovery_only", "automatic_preparation", "approved_execution"} else "discovery_only"

    discovery_service.enqueue_task(
        db,
        "platform_search",
        json.dumps({
            "trigger": "scheduled",
            "platform_ids": enabled_ids,
            "retrieval_methods": ["web_search"],
            "automation_mode": automation_mode,
        }),
    )
    profile_service.set_text_control(db, "last_scheduled_discovery_at", datetime.now(UTC).isoformat())
    db.add(
        PersistedEvent(
            event_type="SCHEDULED_DISCOVERY_TRIGGERED",
            summary=f"Periodic discovery task queued automatically ({freq})",
            source="scheduler",
            outcome="success",
        )
    )
    db.commit()
    logger.info("Periodic scheduled discovery task queued successfully.")
    return True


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
