"""Standalone Proof of Concept: Independent Internship Discovery via Tavily Search API.

- Uses existing `httpx` dependency.
- Bounded to <= 12 basic search requests (1 credit each = <= 12 credits).
- Does NOT touch PostgreSQL, Gmail, Groq, or frontend.
- Produces `docs/TAVILY_POC_REPORT.md`.
"""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse
import httpx
from dotenv import load_dotenv

load_dotenv()

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
TAVILY_ENDPOINT = "https://api.tavily.com/search"

PLATFORM_QUERIES: list[tuple[str, list[str], str]] = [
    ("Internshala", ["internshala.com"], "Software Engineer OR Full Stack OR Python Developer internship Mumbai OR Remote"),
    ("Internshala", ["internshala.com"], "Generative AI OR Machine Learning OR Data Science internship Mumbai OR Remote"),
    ("Naukri", ["naukri.com"], "Software Engineer Intern OR SDE Intern OR Backend Intern Mumbai OR Remote"),
    ("Naukri", ["naukri.com"], "AI Engineer Intern OR Machine Learning Intern OR Data Analyst Intern Mumbai OR Remote"),
    ("Indeed India", ["in.indeed.com"], "Software Developer Intern OR React Intern OR Python Intern Mumbai OR Remote"),
    ("Indeed India", ["in.indeed.com"], "AI Intern OR ML Intern OR Data Science Intern Mumbai OR Remote"),
    ("Unstop", ["unstop.com"], "Software Engineering OR Full Stack OR Backend internship Mumbai OR Remote"),
    ("Unstop", ["unstop.com"], "Generative AI OR Machine Learning OR Data Science internship"),
    ("Wellfound", ["wellfound.com"], "Software Engineer Intern OR Full Stack Intern India Remote OR Mumbai"),
    ("Wellfound", ["wellfound.com"], "AI Engineer Intern OR ML Intern India Remote"),
    ("WorkIndia", ["workindia.in"], "Software Developer Intern OR Web Developer Intern Mumbai"),
    ("WorkIndia", ["workindia.in"], "Python Developer Intern OR Data Analyst Intern Mumbai"),
]


def classify_url(platform: str, url: str, title: str, content: str) -> str:
    low_u = url.lower()
    low_t = title.lower()
    low_c = content.lower()
    parsed = urlparse(low_u)
    path = parsed.path.strip("/")

    if not path:
        return "company_homepage"

    # Generic search / category pages
    if platform == "Internshala" and ("/internships/" in low_u and "/internship/detail/" not in low_u):
        return "generic_search_page"
    if platform == "Naukri" and ("-jobs" in low_u and "/job-listings-" not in low_u):
        return "generic_search_page"
    if platform == "Indeed India" and ("/q-" in low_u or path in {"jobs", "internships"}):
        return "generic_search_page"
    if platform == "Unstop" and ("/internships?" in low_u or path == "internships"):
        return "generic_search_page"
    if platform == "Wellfound" and ("/role/" in low_u or path == "jobs"):
        return "generic_search_page"

    # Full-time vs internship
    if not re.search(r"\b(intern|internship|internships)\b", f"{low_t} {low_c[:400]}"):
        return "full_time_or_other"

    return "individual_vacancy"


def verify_posting_url(url: str) -> str:
    try:
        with httpx.Client(timeout=6.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CareerPilot-PoC/1.0"},
            )
            if resp.status_code in {401, 403, 429, 503}:
                return f"unverified_blocked_http_{resp.status_code}"
            if resp.status_code == 404:
                return "expired_404"
            if resp.status_code != 200:
                return f"unverified_http_{resp.status_code}"
            body_low = resp.text[:30000].lower()
            if any(k in body_low for k in ("captcha", "cloudflare", "verify you are human")):
                return "unverified_captcha"
            if any(k in body_low for k in ("no longer accepting applications", "this job has expired", "job is closed", "internship has expired")):
                return "expired_closed"
            return "verified_open"
    except Exception as exc:
        return f"unverified_error_{type(exc).__name__}"


def run_poc() -> None:
    if not TAVILY_API_KEY:
        raise RuntimeError("TAVILY_API_KEY is not set in .env")

    seen_urls: set[str] = set()
    platform_stats: dict[str, dict] = {}
    best_results: list[dict] = []

    with httpx.Client(timeout=15.0) as client:
        for platform, domains, query in PLATFORM_QUERIES:
            st = platform_stats.setdefault(platform, {
                "queries": 0,
                "credits": 0,
                "returned": 0,
                "individual_vacancies": 0,
                "relevant_internships": 0,
                "verified_open": 0,
                "expired": 0,
                "duplicates": 0,
                "blocked": 0,
            })
            st["queries"] += 1
            st["credits"] += 1

            resp = client.post(
                TAVILY_ENDPOINT,
                json={
                    "api_key": TAVILY_API_KEY,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": 5,
                    "include_domains": domains,
                },
            )
            if resp.status_code != 200:
                print(f"[{platform}] Tavily error {resp.status_code}")
                continue

            results = resp.json().get("results", [])
            st["returned"] += len(results)

            for r in results:
                url = r.get("url", "").strip()
                title = r.get("title", "").strip()
                content = r.get("content", "").strip()
                if not url:
                    continue
                if url in seen_urls:
                    st["duplicates"] += 1
                    continue
                seen_urls.add(url)

                kind = classify_url(platform, url, title, content)
                if kind == "individual_vacancy":
                    st["individual_vacancies"] += 1
                    st["relevant_internships"] += 1
                    ver = verify_posting_url(url)
                    if ver == "verified_open":
                        st["verified_open"] += 1
                    elif ver.startswith("expired"):
                        st["expired"] += 1
                    else:
                        st["blocked"] += 1

                    best_results.append({
                        "platform": platform,
                        "title": title,
                        "url": url,
                        "verification": ver,
                        "snippet": content[:220],
                    })

    # Write report
    lines = [
        "# Tavily Independent Discovery PoC Report",
        "",
        "| Platform | Queries | Credits | Returned | Individual Vacancies | Relevant | Verified Open | Expired | Duplicates | Blocked/Unverified |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    total_credits = 0
    total_returned = 0
    for plat, s in platform_stats.items():
        total_credits += s["credits"]
        total_returned += s["returned"]
        lines.append(
            f"| {plat} | {s['queries']} | {s['credits']} | {s['returned']} | "
            f"{s['individual_vacancies']} | {s['relevant_internships']} | {s['verified_open']} | "
            f"{s['expired']} | {s['duplicates']} | {s['blocked']} |"
        )
    lines.extend([
        "",
        f"**Total Credits Consumed:** {total_credits} / 20 max",
        f"**Total Results Inspected:** {total_returned}",
        "",
        "## Individual Vacancy Results",
        "",
    ])
    for item in best_results[:15]:
        lines.append(f"- **[{item['platform']}]** {item['title']} — `{item['verification']}`")
        lines.append(f"  - URL: {item['url']}")

    Path("docs/TAVILY_POC_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"PoC complete: {total_credits} credits, {total_returned} results, {len(best_results)} individual vacancies.")


if __name__ == "__main__":
    run_poc()
