import json
import re
from datetime import UTC, datetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.encryption import EncryptionService
from app.models.matching import Job, Match
from app.schemas.matching import EligibilityStatus, MatchExplanation, MatchOut
from app.services import profile_service

RANKER_VERSION = "v1.0.0"

# Weights must sum to 100.0
DIMENSION_WEIGHTS = {
    "skills": 35.0,
    "projects": 25.0,
    "experience": 15.0,
    "education": 10.0,
    "location_stipend": 10.0,
    "freshness": 5.0,
}

# Canonical skill -> exact word-boundary aliases (prevents Java != JavaScript collision)
SKILL_TAXONOMY: dict[str, list[str]] = {
    "python": ["python", "py"],
    "fastapi": ["fastapi"],
    "sqlalchemy": ["sqlalchemy"],
    "postgresql": ["postgresql", "postgres", "psql"],
    "react": ["react", "reactjs", "react.js"],
    "typescript": ["typescript", "ts"],
    "javascript": ["javascript", "js", "ecmascript"],
    "java": ["java"],
    "genai": ["genai", "generative ai", "llm", "large language model"],
    "ml": ["machine learning", "ml", "scikit-learn", "pytorch", "tensorflow"],
    "data_engineering": ["data engineering", "etl", "spark", "airflow"],
    "docker": ["docker", "container"],
    "git": ["git", "github"],
}


def extract_skills(text: str) -> set[str]:
    """Extract canonical skills using word-boundary regexes."""
    lowered = text.lower()
    found: set[str] = set()
    for canonical, aliases in SKILL_TAXONOMY.items():
        for alias in aliases:
            pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
            if re.search(pattern, lowered):
                found.add(canonical)
                break
    return found


def compute_tfidf_similarity(candidate_text: str, job_text: str) -> float:
    """Compute deterministic TF-IDF cosine similarity in [0.0, 1.0]."""
    if not candidate_text.strip() or not job_text.strip():
        return 0.0
    vectorizer = TfidfVectorizer(stop_words="english", lowercase=True)
    try:
        matrix = vectorizer.fit_transform([candidate_text, job_text])
        sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
        return max(0.0, min(1.0, sim))
    except ValueError:
        return 0.0


def evaluate_eligibility(job: Job, min_stipend_inr: int | None) -> tuple[EligibilityStatus, list[str], list[str]]:
    """Deterministic eligibility gates. Hard conflicts -> EXCLUDED; unknowns -> REVIEW."""
    exclusions: list[str] = []
    unknowns: list[str] = []

    if job.employment_type.lower() != "internship":
        exclusions.append(f"Employment type '{job.employment_type}' is not internship")

    # Location / India-remote gate
    loc = job.location_text.lower()
    scope = job.remote_scope.lower()
    if scope in {"us_only", "eu_only", "ineligible"}:
        exclusions.append(f"Remote scope '{job.remote_scope}' is not eligible for India")
    elif scope == "unknown" and "mumbai" not in loc and "india" not in loc:
        unknowns.append("Location/India-remote eligibility is unknown")

    # Stipend INR monthly normalization
    if job.stipend_min is None or job.stipend_currency is None or job.stipend_period == "unknown":
        unknowns.append("Stipend amount, currency, or period is unknown")
    elif job.stipend_currency.upper() != "INR":
        unknowns.append(f"Stipend currency '{job.stipend_currency}' requires manual conversion")
    else:
        monthly = job.stipend_min
        if job.stipend_period == "yearly":
            monthly = job.stipend_min // 12
        elif job.stipend_period == "hourly":
            monthly = job.stipend_min * 160
        if min_stipend_inr is not None and monthly < min_stipend_inr:
            exclusions.append(f"Normalized monthly stipend {monthly} INR < {min_stipend_inr} INR")

    if exclusions:
        return EligibilityStatus.EXCLUDED, exclusions, unknowns
    if unknowns:
        return EligibilityStatus.REVIEW, exclusions, unknowns
    return EligibilityStatus.ELIGIBLE, exclusions, unknowns


def score_job_for_profile(
    db: Session,
    enc: EncryptionService,
    job: Job,
) -> MatchOut:
    """Evaluate eligibility, compute explainable fit score, and persist Match."""
    profile = profile_service.get_or_seed_profile(db, enc)
    prefs = profile_service.read_preferences(db, enc)
    facts = profile_service.list_facts(db, enc)

    status, exclusions, unknowns = evaluate_eligibility(job, prefs.min_stipend_amount)

    candidate_chunks = [f"{f.category} {f.fact_key} {f.value}" for f in facts]
    candidate_text = " ".join(candidate_chunks)
    job_text = f"{job.title} {job.company_name} {job.description_text}"

    candidate_skills = extract_skills(candidate_text)
    job_skills = extract_skills(job_text)
    matched_skills = sorted(candidate_skills & job_skills)
    gaps = sorted(job_skills - candidate_skills)

    matched_fact_ids = [
        f.id
        for f in facts
        if any(s in extract_skills(f"{f.fact_key} {f.value}") for s in matched_skills)
    ]

    tfidf_sim = compute_tfidf_similarity(candidate_text, job_text)

    # Dimension scoring
    skill_ratio = (len(matched_skills) / len(job_skills)) if job_skills else 0.5
    skills_score = round(DIMENSION_WEIGHTS["skills"] * (0.7 * skill_ratio + 0.3 * tfidf_sim), 2)
    projects_score = round(DIMENSION_WEIGHTS["projects"] * tfidf_sim, 2)
    experience_score = round(
        DIMENSION_WEIGHTS["experience"] * (1.0 if any(f.category == "experience" for f in facts) else 0.3),
        2,
    )
    education_score = round(
        DIMENSION_WEIGHTS["education"] * (1.0 if any(f.category == "education" for f in facts) else 0.0),
        2,
    )
    loc_stipend_score = (
        DIMENSION_WEIGHTS["location_stipend"]
        if status == EligibilityStatus.ELIGIBLE
        else (5.0 if status == EligibilityStatus.REVIEW else 0.0)
    )
    freshness_score = DIMENSION_WEIGHTS["freshness"] if job.posted_at is not None else 2.5

    total_score = round(
        min(
            100.0,
            max(
                0.0,
                skills_score
                + projects_score
                + experience_score
                + education_score
                + loc_stipend_score
                + freshness_score,
            ),
        ),
        2,
    )

    if status == EligibilityStatus.EXCLUDED:
        total_score = 0.0

    explanation = MatchExplanation(
        matched_fact_ids=matched_fact_ids,
        matched_skills=matched_skills,
        gaps=gaps,
        unknowns=unknowns,
        exclusion_reasons=exclusions,
        evidence_snippets=[job.description_text[:200]] if job.description_text else [],
        dimension_scores={
            "skills": skills_score,
            "projects": projects_score,
            "experience": experience_score,
            "education": education_score,
            "location_stipend": loc_stipend_score,
            "freshness": freshness_score,
        },
        tfidf_similarity=round(tfidf_sim, 4),
    )

    match_row = db.scalar(
        select(Match).where(Match.owner_id == profile.owner_id, Match.job_id == job.id)
    )
    if match_row is None:
        match_row = Match(
            owner_id=profile.owner_id,
            job_id=job.id,
            profile_revision=profile.revision,
            eligibility_status=status.value,
            fit_score=total_score,
            ranker_version=RANKER_VERSION,
            explanation_json=explanation.model_dump_json(),
        )
        db.add(match_row)
    else:
        match_row.profile_revision = profile.revision
        match_row.eligibility_status = status.value
        match_row.fit_score = total_score
        match_row.ranker_version = RANKER_VERSION
        match_row.explanation_json = explanation.model_dump_json()

    db.flush()
    return MatchOut(
        id=match_row.id,
        job_id=job.id,
        company_name=job.company_name,
        job_title=job.title,
        profile_revision=match_row.profile_revision,
        eligibility_status=EligibilityStatus(match_row.eligibility_status),
        fit_score=match_row.fit_score,
        ranker_version=match_row.ranker_version,
        explanation=explanation,
        updated_at=match_row.updated_at,
    )
