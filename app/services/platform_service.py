"""Platform-first internship discovery registry and search query generator."""

import json
import logging
from datetime import UTC, datetime
from urllib.parse import quote_plus
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.models.discovery import Platform
from app.models.foundation import SystemSetting

logger = logging.getLogger("careerpilot.platforms")

PLATFORM_DEFINITIONS = [
    {
        "platform_id": "internshala",
        "name": "Internshala",
        "website": "https://internshala.com/",
        "priority": "primary",
        "supported_methods": ["email_alerts", "assisted_search"],
        "default_enabled": True,
    },
    {
        "platform_id": "unstop",
        "name": "Unstop",
        "website": "https://unstop.com/internships",
        "priority": "primary",
        "supported_methods": ["email_alerts", "assisted_search"],
        "default_enabled": True,
    },
    {
        "platform_id": "naukri",
        "name": "Naukri",
        "website": "https://www.naukri.com/",
        "priority": "primary",
        "supported_methods": ["email_alerts", "assisted_search"],
        "default_enabled": True,
    },
    {
        "platform_id": "indeed",
        "name": "Indeed",
        "website": "https://in.indeed.com/",
        "priority": "primary",
        "supported_methods": ["email_alerts", "assisted_search"],
        "default_enabled": True,
    },
    {
        "platform_id": "wellfound",
        "name": "Wellfound",
        "website": "https://wellfound.com/jobs",
        "priority": "secondary",
        "supported_methods": ["email_alerts", "assisted_search"],
        "default_enabled": False,
    },
    {
        "platform_id": "workindia",
        "name": "WorkIndia",
        "website": "https://www.workindia.in/jobs/",
        "priority": "secondary",
        "supported_methods": ["email_alerts", "assisted_search"],
        "default_enabled": False,
    },
]

SEARCH_GROUPS: dict[str, list[str]] = {
    "software_engineering": [
        "Software Engineer Intern",
        "SDE Intern",
        "Software Development Intern",
        "Software Engineering Internship",
    ],
    "full_stack": [
        "Full Stack Developer Intern",
        "MERN Stack Intern",
        "Web Developer Intern",
    ],
    "frontend": [
        "Frontend Developer Intern",
        "React Developer Intern",
        "JavaScript Developer Intern",
    ],
    "backend": [
        "Backend Developer Intern",
        "Python Developer Intern",
        "API Developer Intern",
        "FastAPI Intern",
    ],
    "generative_ai": [
        "Generative AI Intern",
        "LLM Engineer Intern",
        "AI Engineer Intern",
        "AI Automation Intern",
        "Applied AI Intern",
    ],
    "machine_learning": [
        "Machine Learning Intern",
        "ML Engineer Intern",
        "AI Research Intern",
    ],
    "data": [
        "Data Analyst Intern",
        "Data Science Intern",
        "Data Engineering Intern",
    ],
}


def ensure_platforms_seeded(db: Session) -> list[Platform]:
    """Ensure all 6 canonical platforms exist in the database without overwriting user toggles."""
    existing = {p.platform_id: p for p in db.scalars(select(Platform)).all()}
    created = False
    for pdef in PLATFORM_DEFINITIONS:
        pid = str(pdef["platform_id"])
        if pid not in existing:
            plat = Platform(
                platform_id=pid,
                name=str(pdef["name"]),
                website=str(pdef["website"]),
                priority=str(pdef["priority"]),
                supported_methods_json=json.dumps(pdef["supported_methods"]),
                enabled=bool(pdef["default_enabled"]),
                connection_status="setup_required",
            )
            db.add(plat)
            created = True
    if created:
        db.commit()
    return list(db.scalars(select(Platform).order_by(Platform.id.asc())).all())


def get_gmail_connection_state(db: Session) -> str:
    """Return 'connected' if Gmail OAuth token is stored, else 'setup_required'."""
    from app.models.email import OAuthConnection
    token = db.scalar(select(OAuthConnection).where(OAuthConnection.provider == "gmail", OAuthConnection.revoked == False))
    if token and token.encrypted_tokens:
        return "connected"
    return "setup_required"


def build_platform_search_url(platform_id: str, domains: list[str], locations: list[str], min_stipend: int = 7000) -> dict[str, str]:
    """Generate a targeted official platform search URL and query string based on saved preferences."""
    # Pick primary keyword from enabled domains
    keywords: list[str] = []
    for d in domains:
        d_norm = d.lower().replace(" ", "_").replace("-", "_")
        if d_norm in SEARCH_GROUPS:
            keywords.append(SEARCH_GROUPS[d_norm][0])
    if not keywords:
        keywords = ["Software Engineer Intern", "Python Developer Intern"]

    query_str = " OR ".join(keywords[:3])
    short_kw = keywords[0]
    loc_str = "Mumbai" if any("mumbai" in l.lower() for l in locations) else "Remote"
    is_remote = any("remote" in l.lower() for l in locations)

    q_enc = quote_plus(short_kw)
    loc_enc = quote_plus(loc_str)

    if platform_id == "internshala":
        slug = short_kw.lower().replace(" ", "-")
        if is_remote:
            url = f"https://internshala.com/internships/work-from-home-{slug}-internships/"
        else:
            url = f"https://internshala.com/internships/{slug}-internship-in-mumbai/"
    elif platform_id == "unstop":
        url = f"https://unstop.com/internships?search={q_enc}&oppstatus=open"
    elif platform_id == "naukri":
        url = f"https://www.naukri.com/{short_kw.lower().replace(' ', '-')}-jobs?k={q_enc}&l={loc_enc}"
    elif platform_id == "indeed":
        url = f"https://in.indeed.com/jobs?q={q_enc}&l={loc_enc}&sc=0kf%3Ajt%28internship%29%3B"
    elif platform_id == "wellfound":
        url = f"https://wellfound.com/jobs?q={q_enc}"
    elif platform_id == "workindia":
        url = f"https://www.workindia.in/jobs/?search={q_enc}"
    else:
        url = f"https://www.google.com/search?q={q_enc}+{loc_enc}"

    return {
        "platform_id": platform_id,
        "query": query_str,
        "search_url": url,
    }


def serialize_platform(plat: Platform, gmail_state: str, domains: list[str], locations: list[str], min_stipend: int) -> dict:
    methods = json.loads(plat.supported_methods_json or "[]")
    search_info = build_platform_search_url(plat.platform_id, domains, locations, min_stipend)
    # Determine honest available mode (Tavily web_search is independent of Gmail alerts)
    has_tavily = bool(get_settings().tavily_api_key)
    if has_tavily and gmail_state == "connected":
        available_mode = "Web Search (Tavily) + Email Alerts"
        conn_status = "connected"
    elif has_tavily:
        available_mode = "Web Search Ready (Tavily) | Email Alerts setup required"
        conn_status = "ready"
    elif gmail_state == "connected" and "email_alerts" in methods:
        available_mode = "Email alerts connected"
        conn_status = "connected"
    elif "email_alerts" in methods:
        available_mode = "Email alerts setup required"
        conn_status = "setup_required"
    else:
        available_mode = "Assisted manual search"
        conn_status = "assisted_only"

    return {
        "id": plat.id,
        "platform_id": plat.platform_id,
        "name": plat.name,
        "website": plat.website,
        "priority": plat.priority,
        "supported_methods": methods,
        "enabled": plat.enabled,
        "connection_status": conn_status,
        "available_mode": available_mode,
        "direct_search_available": False,
        "last_attempted_search": plat.last_attempted_search.isoformat() if plat.last_attempted_search else None,
        "last_successful_search": plat.last_successful_search.isoformat() if plat.last_successful_search else None,
        "genuine_internships_retrieved": plat.genuine_internships_retrieved,
        "relevant_matches_count": plat.relevant_matches_count,
        "last_failure_reason": plat.last_failure_reason,
        "assisted_search_url": search_info["search_url"],
        "assisted_search_query": search_info["query"],
    }
