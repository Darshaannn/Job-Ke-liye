"""Tavily Web Search integration for independent internship discovery (Checkpoint 4A).

- Uses TAVILY_API_KEY from .env.
- Enforces basic search only, <= 12 requests/run, <= 600 credits/month.
- Positive posting URL pattern matching & strict vacancy verification.
"""

from datetime import UTC, datetime
import logging
import re
from urllib.parse import urlparse
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.foundation import SystemSetting
from app.services import profile_service
from app.services.alert_parser import (
    ParsedVacancy,
    _extract_location_and_arrangement,
    _extract_posting_id,
    _extract_stipend,
    is_valid_employer_name,
    is_valid_job_title,
)

logger = logging.getLogger("careerpilot.web_search")

TAVILY_ENDPOINT = "https://api.tavily.com/search"
MAX_REQUESTS_PER_RUN = 12
MONTHLY_CREDIT_LIMIT = 600

PLATFORM_DOMAINS: dict[str, list[str]] = {
    "internshala": ["internshala.com"],
    "naukri": ["naukri.com"],
    "indeed": ["in.indeed.com"],
    "unstop": ["unstop.com"],
    "wellfound": ["wellfound.com"],
    "workindia": ["workindia.in"],
}

POSITIVE_POSTING_PATTERNS: dict[str, re.Pattern[str]] = {
    "internshala": re.compile(r"internshala\.com/internship/detail/[a-z0-9-]+", re.I),
    "naukri": re.compile(r"naukri\.com/job-listings-[a-z0-9-]+", re.I),
    "indeed": re.compile(r"in\.indeed\.com/(?:viewjob|rc/clk)\?", re.I),
    "unstop": re.compile(r"unstop\.com/internships/[a-z0-9-]+-\d+", re.I),
    "wellfound": re.compile(r"wellfound\.com/jobs/\d+", re.I),
    "workindia": re.compile(r"workindia\.in/jobs/[a-z0-9-]+", re.I),
}


def _monthly_credit_key() -> str:
    return f"tavily_credits_{datetime.now(UTC).strftime('%Y_%m')}"


def get_search_budget(db: Session) -> dict[str, int]:
    key = _monthly_credit_key()
    row = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    used = int(row.value_text) if row and row.value_text and row.value_text.isdigit() else 0
    return {
        "monthly_limit": MONTHLY_CREDIT_LIMIT,
        "credits_used": used,
        "credits_remaining": max(0, MONTHLY_CREDIT_LIMIT - used),
    }


def reserve_search_credits(db: Session, count: int, request_id: str | None = None) -> bool:
    """Atomically reserve `count` Tavily credits using a row-level lock (FOR UPDATE).

    If `request_id` is provided, the reservation is idempotent across retries/restarts.
    Returns True if reservation succeeded within MONTHLY_CREDIT_LIMIT, False otherwise.
    """
    if count <= 0:
        return True
    if request_id:
        res_key = f"tavily_res_{request_id}"
        existing_res = db.scalar(select(SystemSetting).where(SystemSetting.key == res_key))
        if existing_res is not None:
            return True
    key = _monthly_credit_key()
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == key).with_for_update()
    )
    if row is None:
        row = SystemSetting(key=key, value_text="0")
        db.add(row)
        db.flush()
        row = db.scalar(
            select(SystemSetting).where(SystemSetting.key == key).with_for_update()
        )
    used = int(row.value_text) if row and row.value_text and row.value_text.isdigit() else 0
    if used + count > MONTHLY_CREDIT_LIMIT:
        return False
    assert row is not None
    row.value_text = str(used + count)
    if request_id:
        db.add(SystemSetting(key=f"tavily_res_{request_id}", value_text=str(count)))
    db.flush()
    return True


def _consume_credits(db: Session, count: int, request_id: str | None = None) -> None:
    if not reserve_search_credits(db, count, request_id=request_id):
        raise RuntimeError(f"Monthly Tavily credit limit ({MONTHLY_CREDIT_LIMIT}) exceeded")


def is_valid_posting_url(platform_id: str, url: str) -> bool:
    if not url:
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    allowed = PLATFORM_DOMAINS.get(platform_id, [])
    if not any(host == d or host.endswith("." + d) for d in allowed):
        return False
    pat = POSITIVE_POSTING_PATTERNS.get(platform_id)
    if not pat:
        return False
    return bool(pat.search(url))


def verify_posting_url_strict(url: str) -> str:
    """Distinguish verified_open, needs_verification, and expired_closed.
    HTTP 200 without positive listing evidence is NOT marked verified_open.
    """
    try:
        with httpx.Client(timeout=6.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CareerPilot/1.0"},
            )
            if resp.status_code in {404, 410}:
                return "expired_closed"
            if resp.status_code in {401, 403, 429, 503}:
                return "needs_verification"
            if resp.status_code != 200:
                return "needs_verification"

            body_low = resp.text[:35000].lower()
            if any(k in body_low for k in ("captcha", "cloudflare", "verify you are human")):
                return "needs_verification"
            if any(
                k in body_low
                for k in (
                    "no longer accepting applications",
                    "this job has expired",
                    "job is closed",
                    "internship has expired",
                    "position has been filled",
                    "registration closed",
                    "registrations closed",
                    "opportunity has ended",
                    "deadline has passed",
                    "applications closed",
                )
            ):
                return "expired_closed"
            # Require listing-specific availability evidence; generic words like
            # "Apply Now", "Job Description", and "Responsibilities" are insufficient.
            listing_markers = (
                "application deadline",
                "apply by",
                "last date",
                "posted on",
                "number of openings",
                "openings:",
                "stipend",
                "duration",
                "actively hiring",
            )
            if sum(1 for m in listing_markers if m in body_low) >= 2:
                return "verified_open"
            return "needs_verification"
    except Exception:
        return "needs_verification"


def build_platform_queries(platform_id: str, domains: list[str], locations: list[str]) -> list[str]:
    loc_str = "Mumbai OR Remote" if not locations else " OR ".join(
        "Mumbai" if "mumbai" in l.lower() else "Remote" for l in locations[:2]
    )
    if domains:
        mid = max(1, (len(domains) + 1) // 2)
        group_a = " OR ".join(f"{d} Intern" for d in domains[:mid])
        group_b = " OR ".join(f"{d} Intern" for d in domains[mid:]) if domains[mid:] else ""
        queries = [f"{group_a} {loc_str}"]
        if group_b:
            queries.append(f"{group_b} {loc_str}")
        return queries
    role_a = "Software Engineer Intern OR Full Stack Intern OR Python Intern"
    role_b = "Generative AI Intern OR Machine Learning Intern OR Data Science Intern"
    return [f"{role_a} {loc_str}", f"{role_b} {loc_str}"]


def _clean_employer_suffixes(employer: str) -> str:
    # Strip trailing location/salary suffixes like " - Mumbai", " in Belapur, mumbai, Salary..."
    e = re.split(r"\s+(?:in|at)\s+(?:Mumbai|Navi Mumbai|Thane|Belapur|Vashi|Andheri|Malad|Pune|Bengaluru|Bangalore|Delhi|Hyderabad|Remote)\b", employer, flags=re.I)[0]
    e = re.split(r"\s*[-–|]\s*(?:Mumbai|Navi Mumbai|Thane|Remote|India)\b", e, flags=re.I)[0]
    e = re.split(r",\s*Salary\b", e, flags=re.I)[0]
    return e.strip(" -–,.")


def _extract_title_and_employer(raw_title: str, content: str) -> tuple[str | None, str | None]:
    # Common patterns: "Role - Company" or "Role at Company | Platform"
    clean_t = re.split(r"\s*\|\s*", raw_title)[0].strip()
    m = re.match(r"^(?P<title>.+?)\s+(?:at|@|-|–)\s+(?P<company>[A-Za-z0-9\s&.,()-]{2,60})$", clean_t)
    if m:
        t = m.group("title").strip(" -–,.")
        c = _clean_employer_suffixes(m.group("company"))
        if is_valid_job_title(t) and is_valid_employer_name(c):
            return t, c
    # Fallback: check "at <Company>" in content
    m2 = re.search(r"\bat\s+([A-Z][A-Za-z0-9\s&.,-]{2,45})", content[:300])
    if m2:
        c2 = _clean_employer_suffixes(m2.group(1))
        if is_valid_job_title(clean_t) and is_valid_employer_name(c2):
            return clean_t, c2
    return None, None


def search_platform_vacancies(
    db: Session,
    platform_id: str,
    domains: list[str],
    locations: list[str],
    max_queries: int = 2,
    request_id: str | None = None,
    days: int = 7,
) -> dict[str, object]:
    """Execute bounded Tavily basic search for a single platform."""
    api_key = get_settings().tavily_api_key
    if not api_key:
        return {
            "status": "blocked",
            "error": "TAVILY_API_KEY is not configured in .env",
            "queries_executed": 0,
            "credits_consumed": 0,
            "results_retrieved": 0,
            "vacancies": [],
        }

    budget = get_search_budget(db)
    if budget["credits_remaining"] <= 0:
        return {
            "status": "blocked",
            "error": f"Monthly Tavily credit limit ({MONTHLY_CREDIT_LIMIT}) reached.",
            "queries_executed": 0,
            "credits_consumed": 0,
            "results_retrieved": 0,
            "vacancies": [],
        }

    allowed_domains = PLATFORM_DOMAINS.get(platform_id)
    if not allowed_domains:
        return {
            "status": "blocked",
            "error": f"Unknown platform: {platform_id}",
            "queries_executed": 0,
            "credits_consumed": 0,
            "results_retrieved": 0,
            "vacancies": [],
        }

    queries = build_platform_queries(platform_id, domains, locations)[: min(max_queries, budget["credits_remaining"], MAX_REQUESTS_PER_RUN)]
    queries_executed = 0
    credits_consumed = 0
    results_retrieved = 0
    vacancies: list[dict[str, object]] = []
    seen_urls: set[str] = set()
    errors: list[str] = []

    with httpx.Client(timeout=15.0) as client:
        for q_idx, q in enumerate(queries):
            try:
                # Atomic & persistent credit reservation BEFORE executing request
                req_key = f"{request_id}:{platform_id}:{q_idx}" if request_id else None
                if req_key and db.scalar(select(SystemSetting).where(SystemSetting.key == f"tavily_res_{req_key}")) is not None:
                    continue
                _consume_credits(db, 1, request_id=req_key)
                db.commit()
                queries_executed += 1
                credits_consumed += 1
                resp = client.post(
                    TAVILY_ENDPOINT,
                    json={
                        "api_key": api_key,
                        "query": q,
                        "search_depth": "basic",
                        "days": max(1, min(30, int(days))),
                        "max_results": 5,
                        "include_domains": allowed_domains,
                    },
                )

                if resp.status_code != 200:
                    errors.append(f"Tavily HTTP {resp.status_code}")
                    continue

                results = resp.json().get("results", [])
                results_retrieved += len(results)
                for r in results:
                    url = str(r.get("url", "")).strip()
                    raw_title = str(r.get("title", "")).strip()
                    content = str(r.get("content", "")).strip()
                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)

                    if not is_valid_posting_url(platform_id, url):
                        continue

                    title, employer = _extract_title_and_employer(raw_title, content)
                    if not title or not employer:
                        continue

                    # Pre-fetch filter: canonicalize URL (strip tracking params) and check snippet/DB closures
                    from app.models.discovery import JobOccurrence
                    from app.models.matching import Job
                    from urllib.parse import parse_qsl, urlencode
                    parsed_u = urlparse(url)
                    kept_qs = [
                        (k, v)
                        for k, v in parse_qsl(parsed_u.query, keep_blank_values=False)
                        if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "ref", "source"}
                    ]
                    qs_str = f"?{urlencode(sorted(kept_qs))}" if kept_qs else ""
                    canonical_u = f"{parsed_u.scheme}://{parsed_u.netloc}{parsed_u.path.rstrip('/')}{qs_str}"
                    content_low = content.lower()
                    if any(
                        sig in content_low
                        for sig in (
                            "registration closed",
                            "registrations closed",
                            "opportunity has ended",
                            "deadline has passed",
                            "applications closed",
                            "this job has expired",
                            "no longer accepting",
                        )
                    ):
                        continue
                    existing_job = db.scalar(
                        select(Job)
                        .join(JobOccurrence, JobOccurrence.job_id == Job.id)
                        .where(JobOccurrence.apply_url.in_([url, canonical_u]))
                        .limit(1)
                    )
                    if existing_job is not None:
                        dl = existing_job.application_deadline
                        if dl is not None and dl.tzinfo is None:
                            dl = dl.replace(tzinfo=UTC)
                        if (
                            existing_job.is_closed
                            or existing_job.is_archived
                            or existing_job.verification_status == "expired_closed"
                            or (dl is not None and dl < datetime.now(UTC))
                        ):
                            continue
                        lv = getattr(existing_job, "last_verified_at", None)
                        if lv is not None and lv.tzinfo is None:
                            lv = lv.replace(tzinfo=UTC)
                        within_window = lv is not None and (datetime.now(UTC) - lv).total_seconds() < 86400
                        if existing_job.verification_status == "verified_open" and within_window:
                            ver_status = "verified_open"
                        else:
                            ver_status = verify_posting_url_strict(url)
                            existing_job.last_verified_at = datetime.now(UTC)
                            if ver_status == "expired_closed":
                                existing_job.verification_status = "expired_closed"
                                existing_job.is_closed = True
                                db.flush()
                                continue
                    else:
                        ver_status = verify_posting_url_strict(url)
                    if ver_status == "expired_closed":
                        continue

                    s_min, s_max, currency, period = _extract_stipend(content)
                    loc, arr = _extract_location_and_arrangement(f"{raw_title} {content}")
                    emp_type = "internship" if re.search(r"\b(intern|internship|internships)\b", f"{title} {content[:400]}", re.I) else "unknown"

                    pv = ParsedVacancy(
                        source_platform=platform_id,
                        external_posting_id=_extract_posting_id(url),
                        employer_name=employer,
                        title=title,
                        employment_type=emp_type,
                        description=content[:2000],
                        location=loc,
                        work_arrangement=arr,
                        stipend_min=s_min,
                        stipend_max=s_max,
                        currency=currency,
                        compensation_period=period,
                        original_posting_url=url,
                        application_url=url,
                        publication_date=str(r.get("published_date") or "") or None,
                        evidence=[f"Tavily web_search ({ver_status})"],
                    )
                    vacancies.append({"vacancy": pv, "verification_status": ver_status, "posted_at": str(r.get("published_date") or "")})
            except Exception as exc:
                errors.append(f"Tavily request error: {exc}")

    vacancies.sort(key=lambda v: str(v.get("posted_at") or ""), reverse=True)
    return {
        "status": "completed" if not errors else "partial",
        "error": "; ".join(errors) if errors else None,
        "queries_executed": queries_executed,
        "credits_consumed": credits_consumed,
        "results_retrieved": results_retrieved,
        "vacancies": vacancies,
    }
