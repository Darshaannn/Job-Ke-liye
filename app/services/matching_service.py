import json
import re
from datetime import UTC, datetime
from pydantic import BaseModel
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
    internship_duration: str | None = None,
    joining_availability: str | None = None,
    posting_freshness_days: int | None = None,
) -> tuple[EligibilityStatus, list[str], list[str]]:
    """Deterministic eligibility gates. Hard conflicts -> EXCLUDED; unknowns -> REVIEW."""
    exclusions: list[str] = []
    unknowns: list[str] = []

    # 1. Whole-word regex matching for internship classification
    emp_type = (job.employment_type or "").lower().strip()
    title_lower = (job.title or "").lower()
    desc_lower = (job.description_text or "")[:1500].lower()

    # Whole-word regex patterns (prevents "Internal Communications" matching "intern")
    intern_pattern = r"\b(intern|internship|interns|trainee|fellow|fellowship)\b"
    # Title regex is the ground truth for internship vs non-internship
    has_intern_in_title = bool(re.search(intern_pattern, title_lower))
    
    # Whole-word regex for senior/executive/management/sales non-internships
    senior_pattern = r"\b(manager|lead|director|senior|sr|sr\.|vp|vice president|head|executive|account executive|sales manager|communications manager)\b"
    has_senior_in_title = bool(re.search(senior_pattern, title_lower))

    # A title like "Engineering Manager - Internal Systems" has senior in title and does NOT have intern in title
    if has_senior_in_title and not has_intern_in_title:
        exclusions.append(f"Confirmed senior/full-time role or non-internship position ('{job.title}')")
        is_intern = False
    else:
        is_intern = (
            has_intern_in_title
            or emp_type in {"internship", "intern", "trainee", "fellowship"}
            or bool(re.search(r"\b(internship|student trainee|fellowship)\b", desc_lower))
        )
        if not is_intern:
            if emp_type in {"contract", "part_time", "temporary"}:
                unknowns.append(f"Employment type '{job.employment_type}' may be relevant contract/internship; manual review required")
            else:
                exclusions.append(f"Employment type '{job.employment_type}' is not recognized as internship")

    # 2. Target domain / role check (if target_roles configured)
    if target_roles:
        matched_role = False
        text_to_check = f"{title_lower} {desc_lower}"
        # Technical domains mapped strictly
        for role in target_roles:
            role_key = role.lower().replace("-", "_").replace(" ", "_")
            aliases = SKILL_TAXONOMY.get(role_key, [role.lower()])
            for alias in aliases:
                pattern = r"\b" + re.escape(alias.lower()) + r"\b"
                if re.search(pattern, text_to_check):
                    matched_role = True
                    break
            if matched_role:
                break
        
        # Unrelated domains (sales, legal, customer support, marketing, HR) must be strictly excluded if candidate selected engineering
        unrelated_domains = [
            "sales", "business development", "marketing", "human resources", "talent acquisition",
            "recruiting", "legal", "compliance", "customer support", "accounting", "public relations"
        ]
        has_unrelated = any(re.search(r"\b" + re.escape(ud) + r"\b", title_lower) for ud in unrelated_domains)
        if has_unrelated and not matched_role:
            exclusions.append(f"Role title '{job.title}' belongs to an unrelated domain (not in selected preferences)")
        elif not matched_role:
            # If technical dev keywords present in title or tech description, allow or mark review
            dev_keywords = ["python", "react", "developer", "engineering", "engineer", "software", "tech", "data", "ai", "coding"]
            if any(re.search(r"\b" + re.escape(kw) + r"\b", title_lower) for kw in dev_keywords):
                matched_role = True
            else:
                unknowns.append("Job domain does not explicitly match selected target roles")

    # 3. Location and India-Remote Strict Verification
    loc = (job.location_text or "").lower()
    scope = (job.remote_scope or "").lower()
    work_arr = (job.work_arrangement or "").lower()

    # Confirmed incompatible regions (e.g. US, Americas, Europe, UK, Canada, Ireland, specific US/EU cities and states)
    incompatible_geo = [
        "united states", "usa", "us only", "north america", "san francisco", "new york",
        "europe", "uk only", "emea only", "germany", "france", "canada", "australia",
        "london", "california", "texas", "washington", "austin", "seattle", "dublin", "ireland", "toronto",
        "austin, tx", "lisbon", "lisbon, pt", "london, uk", "barcelona", "bucharest", "belgrade", "vienna", "austria",
        "honolulu, hi", "palo alto, ca", "palo alto", "denver, co", "denver", "chicago, il", "chicago",
        "foster city, ca", "foster city", "uk", "luxembourg", "doha", "qatar", "seoul", "singapore",
        "netherlands", "amsterdam", "poland", "warsaw", "brazil", "japan", "tokyo"
    ]
    full_loc_context = f"{loc} {title_lower}"
    confirmed_incompatible = any(re.search(r"\b" + re.escape(geo) + r"\b", full_loc_context) for geo in incompatible_geo)

    is_mumbai = bool(re.search(r"\b(mumbai|navi mumbai|thane)\b", loc))
    is_other_india = bool(re.search(r"\b(bengaluru|bangalore|delhi|hyderabad|pune|gurugram|gurgaon|noida|chennai|kolkata|ahmedabad)\b", loc))
    is_explicit_india = bool(re.search(r"\b(india)\b", loc)) or scope == "remote_india" or job.country_eligibility == "India"
    is_remote_context = (
        "remote" in loc
        or "work from home" in loc
        or "wfh" in loc
        or "remote" in title_lower
        or scope in {"remote_india", "international_remote_india_eligible", "anywhere", "worldwide"}
        or work_arr == "remote"
    )

    # Evaluate Allowed Locations Preference if specified (Three-state: PASS / FAIL / UNKNOWN)
    if allowed_locations:
        loc_pref_matched = False
        allowed_set = set(allowed_locations)

        # Check Mumbai Onsite / Hybrid
        if ("mumbai_onsite" in allowed_set or "mumbai_hybrid" in allowed_set) and is_mumbai:
            loc_pref_matched = True

        # Check Remote India
        if "remote_india" in allowed_set and (scope == "remote_india" or (is_remote_context and (is_explicit_india or is_mumbai or is_other_india))):
            loc_pref_matched = True

        # Check International Remote Accepting India
        if "international_remote_india_eligible" in allowed_set:
            if scope == "international_remote_india_eligible" or (is_remote_context and (job.country_eligibility == "Worldwide" or "worldwide" in loc or "anywhere" in loc)):
                loc_pref_matched = True

        if not loc_pref_matched:
            if (is_other_india and not is_remote_context) or (confirmed_incompatible and not is_explicit_india):
                exclusions.append(f"Location '{job.location_text}' does not match candidate's selected city/remote preferences ({', '.join(allowed_locations)})")
            elif loc in {"unknown", "", "remote", "work from home", "wfh"} or (is_remote_context and not is_explicit_india):
                unknowns.append(f"Location or country eligibility for '{job.location_text}' is unverified; manual review required")
            else:
                exclusions.append(f"Location '{job.location_text}' does not match candidate's selected city/remote preferences ({', '.join(allowed_locations)})")


    # Country & Geography gates
    if scope in {"us_only", "eu_only", "ineligible", "north_america_only"}:
        exclusions.append(f"Remote scope '{job.remote_scope}' is strictly not eligible for candidates in India")
    elif confirmed_incompatible and not is_explicit_india and not is_mumbai and not is_other_india:
        exclusions.append(f"Location '{job.location_text}' is outside India and not eligible for Indian candidates")
    elif "apac" in loc and not is_explicit_india:
        # APAC eligibility does NOT automatically imply India eligibility -> Needs Review
        unknowns.append(f"Location '{job.location_text}' lists APAC; explicit India candidate eligibility must be verified")
    elif not is_explicit_india and not is_mumbai and not is_other_india:
        if is_remote_context and (job.country_eligibility == "Worldwide" or "worldwide" in loc or "anywhere" in loc):
            # Worldwide remote qualifies only when there is no contradictory restriction
            pass
        else:
            unknowns.append(f"Country eligibility for location '{job.location_text}' is unverified; manual review required")

    # 4. Posting Freshness Filter
    if posting_freshness_days and job.posted_at:
        posted = job.posted_at
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=UTC)
        age_days = (datetime.now(UTC) - posted).days
        if age_days > posting_freshness_days:
            exclusions.append(f"Posting age ({age_days} days) exceeds maximum freshness preference ({posting_freshness_days} days)")

    # 5. Stipend INR monthly normalization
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

    # 6. Internship Duration Evaluation
    if internship_duration and internship_duration.lower() not in {"any", "unknown", ""}:
        pref_dur_lower = internship_duration.lower().strip()
        job_dur = (job.internship_duration or "").lower()
        if job_dur:
            # If job specifies a duration, check if it conflicts
            m_job_dur = re.search(r"(\d+)\s*(month|mo)", job_dur)
            m_pref_dur = re.search(r"(\d+)\s*(month|mo)", pref_dur_lower)
            if m_job_dur and m_pref_dur:
                job_months = int(m_job_dur.group(1))
                pref_months = int(m_pref_dur.group(1))
                if job_months > pref_months + 3:
                    exclusions.append(f"Internship duration ({job_months} months) exceeds candidate's preferred duration ({pref_months} months)")
        else:
            unknowns.append("Internship duration is not specified in job posting; manual verification required")

    # 7. Joining Availability Evaluation
    if joining_availability and joining_availability.lower() not in {"any", "immediate", ""}:
        avail_lower = joining_availability.lower().strip()
        job_joining = (job.joining_requirements or "").lower()
        if job_joining and "immediate" in job_joining and "immediate" not in avail_lower:
            unknowns.append(f"Job requires immediate joining; candidate availability is '{joining_availability}'")

    if getattr(job, "verification_status", None) == "needs_verification":
        unknowns.append("Posting availability is unverified; manual review required")

    if exclusions:

        return EligibilityStatus.EXCLUDED, exclusions, unknowns
    if unknowns:
        return EligibilityStatus.REVIEW, exclusions, unknowns
    return EligibilityStatus.ELIGIBLE, exclusions, unknowns


class CandidateMatchContext(BaseModel):
    owner_id: str
    revision: int
    min_stipend_inr: int | None
    flag_unknown_stipend: bool
    allowed_locations: list[str]
    target_roles: list[str]
    internship_duration: str | None
    joining_availability: str | None
    posting_freshness_days: int | None
    candidate_skills: list[str]
    candidate_text: str
    fact_ids_and_skills: list[tuple[int, list[str]]]
    has_experience: bool
    has_education: bool


def build_candidate_match_context(
    db: Session,
    enc: EncryptionService,
) -> CandidateMatchContext:
    profile = profile_service.get_or_seed_profile(db, enc)
    prefs = profile_service.read_preferences(db, enc)
    facts = profile_service.list_facts(db, enc)

    candidate_chunks = [f"{f.category} {f.fact_key} {f.value}" for f in facts]
    candidate_text = " ".join(candidate_chunks)
    candidate_skills = sorted(extract_skills(candidate_text))

    fact_ids_and_skills = [
        (f.id, sorted(extract_skills(f"{f.fact_key} {f.value}")))
        for f in facts
    ]

    return CandidateMatchContext(
        owner_id=profile.owner_id,
        revision=profile.revision,
        min_stipend_inr=prefs.min_stipend_amount,
        flag_unknown_stipend=prefs.flag_unknown_stipend,
        allowed_locations=[loc.value for loc in prefs.allowed_locations],
        target_roles=[role.value for role in prefs.target_roles],
        internship_duration=prefs.internship_duration,
        joining_availability=prefs.joining_availability,
        posting_freshness_days=prefs.posting_freshness_days,
        candidate_skills=candidate_skills,
        candidate_text=candidate_text,
        fact_ids_and_skills=fact_ids_and_skills,
        has_experience=any(f.category == "experience" for f in facts),
        has_education=any(f.category == "education" for f in facts),
    )


def score_job_with_context(
    db: Session,
    ctx: CandidateMatchContext,
    job: Job,
    flush: bool = True,
) -> MatchOut:
    """Fast-fail eligibility check before executing TF-IDF or skill extraction."""
    status, exclusions, unknowns = evaluate_eligibility(
        job=job,
        min_stipend_inr=ctx.min_stipend_inr,
        flag_unknown_stipend=ctx.flag_unknown_stipend,
        allowed_locations=ctx.allowed_locations,
        target_roles=ctx.target_roles,
        internship_duration=ctx.internship_duration,
        joining_availability=ctx.joining_availability,
        posting_freshness_days=ctx.posting_freshness_days,
    )

    if status == EligibilityStatus.EXCLUDED:
        # Fast-fail optimization: skip expensive TF-IDF and skill extraction for excluded jobs
        total_score = 0.0
        explanation = MatchExplanation(
            matched_fact_ids=[],
            matched_skills=[],
            gaps=[],
            unknowns=unknowns,
            exclusion_reasons=exclusions,
            evidence_snippets=[job.description_text[:200]] if job.description_text else [],
            dimension_scores={
                "skills": 0.0,
                "projects": 0.0,
                "experience": 0.0,
                "education": 0.0,
                "location_stipend": 0.0,
                "freshness": 0.0,
            },
            tfidf_similarity=0.0,
        )
    else:
        job_text = f"{job.title} {job.company_name} {job.description_text}"
        cand_skills_set = set(ctx.candidate_skills)
        job_skills = extract_skills(job_text)
        matched_skills = sorted(cand_skills_set & job_skills)
        gaps = sorted(job_skills - cand_skills_set)

        matched_fact_ids = [
            fid
            for fid, fskills in ctx.fact_ids_and_skills
            if any(s in fskills for s in matched_skills)
        ]

        tfidf_sim = compute_tfidf_similarity(ctx.candidate_text, job_text)

        # Proposed weights: Technical skills 35%, Relevant projects 25%, Role alignment 20%, Experience 10%, Availability 10%
        skill_ratio = (len(matched_skills) / len(job_skills)) if job_skills else 0.5
        skills_score = round(35.0 * (0.7 * skill_ratio + 0.3 * tfidf_sim), 2)
        projects_score = round(25.0 * min(1.0, (len(matched_fact_ids) / 3.0) * 0.6 + tfidf_sim * 0.4), 2)
        role_hit = 1.0 if any(r.lower() in job.title.lower() for r in (ctx.target_roles or [])) else 0.4
        role_score = round(20.0 * min(1.0, 0.5 * role_hit + 0.5 * tfidf_sim), 2)
        experience_score = round(10.0 * (1.0 if ctx.has_experience else 0.3), 2)
        availability_score = 10.0 if status == EligibilityStatus.ELIGIBLE else (5.0 if status == EligibilityStatus.REVIEW else 0.0)

        total_score = round(
            min(100.0, max(0.0, skills_score + projects_score + role_score + experience_score + availability_score)),
            2,
        )

        reasons_to_apply: list[str] = []
        if matched_skills:
            reasons_to_apply.append(f"Matched {len(matched_skills)} skills: {', '.join(matched_skills[:5])}")
        if matched_fact_ids:
            reasons_to_apply.append(f"Aligned with {len(matched_fact_ids)} verified candidate facts/projects")
        if role_hit >= 1.0:
            reasons_to_apply.append("Strong role title alignment with target domains")

        reasons_to_reconsider: list[str] = list(unknowns)
        if gaps:
            reasons_to_reconsider.append(f"Missing/unconfirmed skills: {', '.join(gaps[:5])}")

        explanation = MatchExplanation(
            matched_fact_ids=matched_fact_ids,
            matched_skills=matched_skills,
            gaps=gaps,
            unknowns=unknowns,
            exclusion_reasons=exclusions,
            evidence_snippets=[job.description_text[:200]] if job.description_text else [],
            dimension_scores={
                "technical_skills": skills_score,
                "relevant_projects": projects_score,
                "role_alignment": role_score,
                "experience": experience_score,
                "availability": availability_score,
            },
            tfidf_similarity=round(tfidf_sim, 4),
            reasons_to_apply=reasons_to_apply,
            reasons_to_reconsider=reasons_to_reconsider,
        )

    match_row = db.scalar(
        select(Match).where(Match.owner_id == ctx.owner_id, Match.job_id == job.id)
    )
    if match_row is None:
        match_row = Match(
            owner_id=ctx.owner_id,
            job_id=job.id,
            profile_revision=ctx.revision,
            eligibility_status=status.value,
            fit_score=total_score,
            ranker_version=RANKER_VERSION,
            explanation_json=explanation.model_dump_json(),
        )
        db.add(match_row)
    else:
        match_row.profile_revision = ctx.revision
        match_row.eligibility_status = status.value
        match_row.fit_score = total_score
        match_row.ranker_version = RANKER_VERSION
        match_row.explanation_json = explanation.model_dump_json()

    if flush:
        db.flush()

    occ_urls = db.scalars(
        select(JobOccurrence.apply_url).where(JobOccurrence.job_id == job.id).order_by(JobOccurrence.id.asc())
    ).all()
    distinct_urls = list(dict.fromkeys((u or "").strip() for u in occ_urls if (u or "").strip()))
    occ = distinct_urls[0] if len(distinct_urls) == 1 else None

    return MatchOut(
        id=match_row.id if match_row.id else 0,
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
        updated_at=match_row.updated_at or datetime.now(UTC),
    )


def score_job_for_profile(
    db: Session,
    enc: EncryptionService,
    job: Job,
) -> MatchOut:
    """Evaluate eligibility, compute explainable fit score, and persist Match."""
    ctx = build_candidate_match_context(db, enc)
    return score_job_with_context(db, ctx, job, flush=True)
