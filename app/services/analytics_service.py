import csv
import io
from collections import Counter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.application import ApplicationAttempt
from app.models.matching import Job, Match
from app.schemas.matching import MatchExplanation


class AnalyticsSummaryOut(BaseModel):
    total_matches: int
    eligible_or_review: int
    confirmed_applications: int
    unconfirmed_attempts: int
    dry_run_attempts: int
    top_skill_gaps: list[tuple[str, int]]


def _escape_csv_cell(val: str) -> str:
    if val and val[0] in ("=", "+", "-", "@"):
        return "'" + val
    return val


def get_analytics_summary(db: Session) -> AnalyticsSummaryOut:
    total_matches = (
        db.scalar(
            select(func.count(Match.id))
            .join(Job, Match.job_id == Job.id)
            .where(Job.is_archived == False, Job.is_closed == False)
        )
        or 0
    )
    eligible_or_review = (
        db.scalar(
            select(func.count(Match.id))
            .join(Job, Match.job_id == Job.id)
            .where(
                Match.eligibility_status.in_(["eligible", "review"]),
                Job.is_archived == False,
                Job.is_closed == False,
            )
        )
        or 0
    )

    confirmed = (
        db.scalar(
            select(func.count(ApplicationAttempt.id)).where(
                ApplicationAttempt.status == "confirmed"
            )
        )
        or 0
    )
    unconfirmed = (
        db.scalar(
            select(func.count(ApplicationAttempt.id)).where(
                ApplicationAttempt.status == "unconfirmed"
            )
        )
        or 0
    )
    dry_run = (
        db.scalar(
            select(func.count(ApplicationAttempt.id)).where(
                ApplicationAttempt.status == "dry_run_ok"
            )
        )
        or 0
    )

    gap_counter: Counter[str] = Counter()
    rows = db.scalars(
        select(Match.explanation_json)
        .join(Job, Match.job_id == Job.id)
        .where(
            Match.eligibility_status.in_(["eligible", "review"]),
            Job.is_archived == False,
            Job.is_closed == False,
        )
    ).all()
    for raw_json in rows:
        exp = MatchExplanation.model_validate_json(raw_json)
        for g in set(exp.gaps):
            gap_counter[g] += 1

    return AnalyticsSummaryOut(
        total_matches=total_matches,
        eligible_or_review=eligible_or_review,
        confirmed_applications=confirmed,
        unconfirmed_attempts=unconfirmed,
        dry_run_attempts=dry_run,
        top_skill_gaps=gap_counter.most_common(10),
    )


def export_analytics_csv(db: Session) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["metric", "value"])
    summary = get_analytics_summary(db)
    writer.writerow(["total_matches", str(summary.total_matches)])
    writer.writerow(["confirmed_applications", str(summary.confirmed_applications)])
    writer.writerow(["unconfirmed_attempts", str(summary.unconfirmed_attempts)])
    for skill, count in summary.top_skill_gaps:
        writer.writerow([_escape_csv_cell(f"gap:{skill}"), str(count)])
    return buf.getvalue()
