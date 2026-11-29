import json
import re
from datetime import UTC, datetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.encryption import EncryptionService
from app.models.discovery import JobOccurrence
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
    "sde": ["software engineering", "software engineer", "sde", "developer", "coding"],
    "frontend": ["frontend", "front-end", "ui", "ux", "css", "html", "tailwind"],
    "backend": ["backend", "back-end", "node", "django", "flask", "api"],
    "full_stack": ["full stack", "fullstack", "mern", "mean"],
    "ai_engineering": ["ai engineering", "ai engineer", "prompt engineering", "langchain", "llamaindex", "rag"],
    "ai_automation": ["ai automation", "agent", "agents", "n8n", "crewai", "autogen"],
    "ai_research": ["ai research", "deep learning", "nlp", "computer vision", "cv", "transformer"],
    "data_analytics": ["data analytics", "data analyst", "power bi", "tableau", "sql", "excel"],
    "data_science": ["data science", "data scientist", "pandas", "numpy", "statistics"],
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


def evaluate_eligibility(
    job: Job,
    min_stipend_inr: int | None,
    flag_unknown_stipend: bool = True,
    allowed_locations: list[str] | None = None,
    target_roles: list[str] | None = None,
) -> tuple[EligibilityStatus, list[str], list[str]]:
    """Deterministic eligibility gates. Hard conflicts -> EXCLUDED; unknowns -> REVIEW."""
    exclusions: list[str] = []
    unknowns: list[str] = []

    # 1. Employment type gate
    emp_type = (job.employment_type or "").lower().strip()
    title_lower = (job.title or "").lower()
    desc_lower = (job.description_text or "")[:1000].lower()

    is_intern = (
        emp_type in {"internship", "intern", "trainee", "fellowship"}
        or "intern" in title_lower
        or "trainee" in title_lower
        or "fellowship" in title_lower
        or "internship" in desc_lower
    )
    is_confirmed_senior_or_ft = (
        emp_type in {"full_time", "full-time", "permanent", "executive"}
        or "senior" in title_lower
        or "director" in title_lower
        or "lead " in title_lower
        or "manager" in title_lower
        or "vp " in title_lower
        or "account executive" in title_lower
    )

    if is_confirmed_senior_or_ft and not is_intern:
        exclusions.append(f"Confirmed senior/full-time or non-internship position ('{job.title}')")
    elif not is_intern:
        if emp_type in {"contract", "part_time", "temporary"}:
            unknowns.append(f"Employment type '{job.employment_type}' may be relevant contract/internship; manual review required")
        else:
            exclusions.append(f"Employment type '{job.employment_type}' is not recognized as internship")

    # 2. Target domain / role check (if target_roles configured)
    # If the role is clearly an internship with matching keywords, consider it eligible
    if target_roles:
        matched_role = False
        text_to_check = f"{title_lower} {desc_lower}"
        for role in target_roles:
            role_key = role.lower()
            aliases = SKILL_TAXONOMY.get(role_key, [role_key.replace("_", " ")])
            for alias in aliases:
                if alias in text_to_check:
                    matched_role = True
                    break
            if matched_role:
                break
        # If it's a confirmed internship with software/dev keywords or intern in title, don't flag unknown
        if not matched_role:
            dev_keywords = {"python", "react", "developer", "engineering", "engineer", "software", "tech", "data", "ai", "coding"}
            if any(kw in text_to_check for kw in dev_keywords):
                matched_role = True
            elif not ("intern" in title_lower):
                unknowns.append("Job domain does not explicitly match selected target roles")

    # 3. Location / India-remote gate
    loc = (job.location_text or "").lower()
    scope = (job.remote_scope or "").lower()
    india_eligible = (
        "india" in loc
        or "mumbai" in loc
        or "bengaluru" in loc
        or "bangalore" in loc
        or "remote" in loc
        or "worldwide" in loc
        or "anywhere" in loc
        or scope in {"remote_india", "international_remote_india_eligible", "anywhere"}
    )

    if scope in {"us_only", "eu_only", "ineligible", "north_america_only"}:
        exclusions.append(f"Remote scope '{job.remote_scope}' is strictly not eligible for candidates in India")
    elif not india_eligible and scope == "unknown":
        unknowns.append("Location/India-remote eligibility is unknown")

    # 4. Stipend INR monthly normalization
    if job.stipend_min is None or job.stipend_currency is None or job.stipend_period == "unknown":
        if flag_unknown_stipend:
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

    status, exclusions, unknowns = evaluate_eligibility(
        job=job,
        min_stipend_inr=prefs.min_stipend_amount,
        flag_unknown_stipend=prefs.flag_unknown_stipend,
        allowed_locations=[loc.value for loc in prefs.allowed_locations],
        target_roles=[role.value for role in prefs.target_roles],
    )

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

    occ = db.scalar(
        select(JobOccurrence.apply_url).where(JobOccurrence.job_id == job.id).limit(1)
    )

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
        candidate_decision=match_row.candidate_decision,
        decision_notes=match_row.decision_notes,
        decided_at=match_row.decided_at,
        location_text=job.location_text,
        remote_scope=job.remote_scope,
        stipend_min=job.stipend_min,
        stipend_currency=job.stipend_currency,
        stipend_period=job.stipend_period,
        apply_url=occ or "",
        posted_at=job.posted_at,
        updated_at=match_row.updated_at,
    )
