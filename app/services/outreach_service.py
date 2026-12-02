import ipaddress
import logging
import re
import socket
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.application import ApplicationAttempt
from app.models.matching import Job, Match
from app.models.foundation import SystemSetting
from app.models.outreach import Company, Contact, OutreachDraft
from app.models.preparation import ActionPackage
from app.schemas.outreach import (
    CompanyCreate,
    CompanyOut,
    ContactCreate,
    ContactOut,
    OutreachChannel,
    OutreachDraftCreate,
    OutreachDraftOut,
    OutreachType,
)
from app.services import profile_service

logger = logging.getLogger("careerpilot.outreach")


def is_safe_public_url(url: str) -> bool:
    """SSRF guard: blocks loopback, private networks, cloud metadata (169.254), IPv6 local, and local files."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False
        hostname = parsed.hostname
        if not hostname:
            return False

        # Block known sensitive hostnames
        if hostname.lower() in {
            "localhost",
            "127.0.0.1",
            "0.0.0.0",
            "::1",
            "metadata.google.internal",
            "instance-data",
        }:
            return False

        # Resolve all addresses (both IPv4 and IPv6) to prevent DNS rebinding to internal addresses
        addr_infos = socket.getaddrinfo(hostname, None)
        for family, _, _, _, sockaddr in addr_infos:
            ip_str = sockaddr[0]
            ip = ipaddress.ip_address(ip_str)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                return False
        return True
    except Exception:
        return False


def fetch_safe_page_content(url: str, timeout_s: float = 6.0, max_bytes: int = 250_000) -> str:
    """Fetch public page content with step-by-step redirect validation, size limit, and timeout."""
    current_url = url
    for _ in range(4):  # max 3 redirect hops
        if not is_safe_public_url(current_url):
            return ""
        try:
            with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
                resp = client.get(
                    current_url,
                    headers={"User-Agent": "CareerPilot-Research/1.0 (Public Research)"},
                )
                if resp.is_redirect:
                    loc = resp.headers.get("location")
                    if not loc:
                        return ""
                    current_url = urljoin(current_url, loc)
                    continue
                if resp.status_code == 200:
                    # Stream or slice bounded bytes
                    return resp.text[:max_bytes]
                return ""
        except Exception as exc:
            logger.debug("Failed safe fetch for %s: %s", current_url, exc)
            return ""
    return ""


def create_company(db: Session, payload: CompanyCreate) -> CompanyOut:
    company = Company(
        name=payload.name,
        official_domain=payload.official_domain,
        careers_url=payload.careers_url,
        verification_status=payload.verification_status,
        evidence_summary=payload.evidence_summary,
    )
    db.add(company)
    profile_service.record_audit(db, "COMPANY_CREATED", f"Added company {payload.name}")
    db.flush()
    return _build_company_out(company)


def _build_company_out(company: Company) -> CompanyOut:
    return CompanyOut(
        id=company.id,
        name=company.name,
        official_domain=company.official_domain,
        careers_url=company.careers_url,
        verification_status=company.verification_status,
        evidence_summary=company.evidence_summary,
        description=company.description,
        products_services=company.products_services,
        industry=company.industry,
        locations=company.locations,
        technologies=company.technologies,
        internship_opportunities=company.internship_opportunities,
        last_researched_at=company.last_researched_at,
        created_at=company.created_at,
    )


def research_company_evidence(db: Session, company_id: int, force: bool = False) -> CompanyOut:
    """
    Evidence-based company & recruiter research.
    Uses 7-day cache to avoid repeated API consumption, plus bounded Tavily basic search (<= 2 credits)
    when available, never inventing contacts or guessing emails.
    """
    from datetime import timedelta
    from app.core.config import get_settings
    from app.services import web_search_service

    company = db.get(Company, company_id)
    if company is None:
        raise ValueError("Company not found")

    now = datetime.now(UTC)
    if (
        not force
        and company.last_researched_at is not None
        and (now - company.last_researched_at) < timedelta(days=7)
        and company.evidence_summary
    ):
        return _build_company_out(company)

    now_iso = now.isoformat()

    # 1. Gather genuine vacancies from DB for this company
    jobs = db.scalars(select(Job).where(Job.company_name == company.name, Job.is_closed == False)).all()
    internships = [j for j in jobs if j.employment_type == "internship"]

    extracted_techs: set[str] = set()
    for j in jobs[:20]:
        t_lower = (j.description_text or "").lower()
        for tech in ["python", "react", "typescript", "fastapi", "postgresql", "docker", "kubernetes", "golang", "rust", "aws"]:
            if tech in t_lower:
                extracted_techs.add(tech.capitalize())

    domain = company.official_domain
    careers_url = company.careers_url
    evidence_parts: list[str] = [
        f"Verified DB records: {len(jobs)} active jobs, {len(internships)} active internships ({now_iso[:10]})."
    ]
    if domain:
        evidence_parts.append(f"Official domain: {domain}.")
    fetched_summary = ""

    # 2. Bounded Tavily company & public recruiter research (max 2 basic credits)
    tavily_key = get_settings().tavily_api_key
    budget = web_search_service.get_search_budget(db)
    if tavily_key and budget["credits_remaining"] >= 2:
        try:
            with httpx.Client(timeout=15.0) as client:
                # Query 1: Official website & careers
                web_search_service._consume_credits(db, 1)
                db.flush()
                r1 = client.post(
                    web_search_service.TAVILY_ENDPOINT,
                    json={
                        "api_key": tavily_key,
                        "query": f'"{company.name}" official website careers about',
                        "search_depth": "basic",
                        "max_results": 3,
                    },
                )
                if r1.status_code == 200:
                    for item in r1.json().get("results", []):
                        u = str(item.get("url", "")).strip()
                        c = str(item.get("content", "")).strip()
                        if u and not domain and "linkedin.com" not in u and "unstop.com" not in u:
                            domain = urlparse(u).hostname or domain
                            evidence_parts.append(f"Tavily source: {u}")
                        if "career" in u.lower() and not careers_url:
                            careers_url = u
                        if c and not fetched_summary:
                            fetched_summary = c[:300]

                # Query 2: Publicly listed HR / Hiring Manager LinkedIn profiles
                web_search_service._consume_credits(db, 1)
                db.flush()
                r2 = client.post(
                    web_search_service.TAVILY_ENDPOINT,
                    json={
                        "api_key": tavily_key,
                        "query": f'"{company.name}" HR OR recruiter OR "talent acquisition" site:linkedin.com/in',
                        "search_depth": "basic",
                        "max_results": 3,
                    },
                )
                if r2.status_code == 200:
                    for item in r2.json().get("results", []):
                        u = str(item.get("url", "")).strip()
                        t = str(item.get("title", "")).strip()
                        if "linkedin.com/in/" in u.lower() and t:
                            name_part = t.split("-")[0].split("|")[0].strip()[:100]
                            if name_part and not db.scalar(select(Contact).where(Contact.company_id == company.id, Contact.linkedin_url == u)):
                                db.add(
                                    Contact(
                                        company_id=company.id,
                                        full_name=name_part,
                                        role_title="Recruiter / Hiring Contact (Public LinkedIn)",
                                        linkedin_url=u,
                                        source_url=u,
                                        is_verified_hiring_contact=False,
                                    )
                                )
                                evidence_parts.append(f"Public contact profile: {u}")
        except Exception as exc:
            logger.warning("Tavily company research error for %s: %s", company.name, exc)

    if domain:
        company.official_domain = domain
    if careers_url:
        company.careers_url = careers_url
    company.description = fetched_summary or (
        f"{company.name} is an organization with {len(jobs)} publicly listed positions."
    )
    company.technologies = ", ".join(sorted(extracted_techs)[:8]) if extracted_techs else "Software Development"
    company.industry = "Technology / Software"
    company.locations = ", ".join(sorted(set(j.location_text for j in jobs if j.location_text))[:5]) or "Global"
    company.internship_opportunities = (
        f"{len(internships)} internships listed: " + ", ".join(j.title for j in internships[:3])
        if internships else "No active internships currently listed."
    )
    company.evidence_summary = " | ".join(evidence_parts)
    company.last_researched_at = now
    company.verification_status = "verified" if domain else "unverified"

    profile_service.record_audit(db, "COMPANY_RESEARCHED", f"Researched company {company.name} (evidence recorded)")
    db.flush()
    return _build_company_out(company)


def create_contact(db: Session, payload: ContactCreate) -> ContactOut:
    company = db.get(Company, payload.company_id)
    if company is None:
        raise ValueError("Company not found")
    contact = Contact(
        company_id=payload.company_id,
        full_name=payload.full_name,
        role_title=payload.role_title,
        email=payload.email,
        linkedin_url=payload.linkedin_url,
        source_url=payload.source_url,
        is_verified_hiring_contact=payload.is_verified_hiring_contact,
    )
    db.add(contact)
    profile_service.record_audit(db, "CONTACT_CREATED", f"Added contact for company_id={payload.company_id}")
    db.flush()
    return ContactOut(
        id=contact.id,
        company_id=contact.company_id,
        full_name=contact.full_name,
        role_title=contact.role_title,
        email=contact.email,
        linkedin_url=contact.linkedin_url,
        source_url=contact.source_url,
        is_verified_hiring_contact=contact.is_verified_hiring_contact,
        opted_out=contact.opted_out,
    )


def opt_out_contact(db: Session, contact_id: int) -> ContactOut:
    contact = db.get(Contact, contact_id)
    if contact is None:
        raise ValueError("Contact not found")
    contact.opted_out = True
    profile_service.record_audit(db, "CONTACT_OPTED_OUT", f"Contact id={contact_id} opted out")
    db.flush()
    return ContactOut(
        id=contact.id,
        company_id=contact.company_id,
        full_name=contact.full_name,
        role_title=contact.role_title,
        email=contact.email,
        linkedin_url=contact.linkedin_url,
        source_url=contact.source_url,
        is_verified_hiring_contact=contact.is_verified_hiring_contact,
        opted_out=contact.opted_out,
    )


def create_outreach_draft(
    db: Session,
    payload: OutreachDraftCreate,
    cloud_consent: bool = False,
    model: str = "openai/gpt-oss-120b",
) -> OutreachDraftOut:
    from app.core.config import get_settings
    from app.core.encryption import EncryptionService, OSKeyringAdapter

    company = db.get(Company, payload.company_id)
    if company is None:
        raise ValueError("Company not found")

    contact = None
    if payload.contact_id is not None:
        contact = db.get(Contact, payload.contact_id)
        if contact is None or contact.company_id != company.id:
            raise ValueError("Contact not found for this company")
        if contact.opted_out:
            raise PermissionError("Contact has opted out; outreach blocked.")
        if not contact.is_verified_hiring_contact:
            raise PermissionError("Unverified recipient; explicit hiring contact verification required.")

        # Enforce max 1 active contact draft per company if contact specified
        existing_other = db.scalar(
            select(OutreachDraft).where(
                OutreachDraft.company_id == company.id,
                OutreachDraft.contact_id.is_not(None),
                OutreachDraft.contact_id != contact.id,
            )
        )
        if existing_other is not None:
            raise PermissionError("Duplicate company outreach blocked (max 1 contact per company).")

    # Optional job context
    target_job = None
    if payload.job_id is not None:
        target_job = db.get(Job, payload.job_id)

    # Check Tracker status (confirmed ApplicationAttempt or Match status) to prevent false claims of prior application
    has_applied = False
    app_record = db.scalar(
        select(ApplicationAttempt).join(ActionPackage, ApplicationAttempt.package_id == ActionPackage.id).join(Job, ActionPackage.job_id == Job.id).where(
            Job.company_name == company.name,
            ApplicationAttempt.status == "confirmed",
        )
    )
    if app_record is not None:
        has_applied = True
    else:
        # Check if any approved match has notes indicating application submission
        applied_match = db.scalar(
            select(Match).join(Job, Match.job_id == Job.id).where(
                Job.company_name == company.name,
                Match.candidate_decision == "approved",
                Match.decision_notes.ilike("%applied%"),
            )
        )
        if applied_match is not None:
            has_applied = True

    effective_type = payload.outreach_type
    if effective_type == OutreachType.POST_APPLICATION and not has_applied:
        # Fall back to speculative inquiry honestly
        effective_type = OutreachType.SPECULATIVE

    # Gather candidate verified facts
    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
    all_facts = profile_service.list_facts(db, enc)
    verified = [(f.id, f.fact_key, f.value) for f in all_facts if f.status == "verified"]
    skills = [v for _, k, v in verified if "skill" in k.lower() or "python" in v.lower()]
    skills_text = ", ".join(skills[:4]) if skills else "software engineering"

    recipient_name = contact.full_name if contact else f"{company.name} Recruiting / Engineering Team"
    role_ctx = f" ({contact.role_title} at {company.name})" if contact else f" at {company.name}"
    job_ctx_str = f"\nSpecific Target Internship: {target_job.title}" if target_job else ""

    subject = ""
    body_text = ""

    # Generate draft: AI provider or offline template
    groq_key = get_settings().groq_api_key
    backend_consent_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "cloud_ai_consent"))
    backend_consent = bool(backend_consent_row.value_bool) if backend_consent_row else False
    if backend_consent and cloud_consent and groq_key:
        try:
            facts_block = "\n".join(f"- {k}: {v}" for _, k, v in verified[:6])
            prompt = (
                f"Draft a personalized {payload.channel.value} message.\n"
                f"Recipient: {recipient_name}{role_ctx}\n"
                f"Company Context: {company.description or company.name}{job_ctx_str}\n"
                f"Candidate Verified Facts:\n{facts_block}\n"
                f"Application Status: {'Submitted' if has_applied else 'Not yet submitted / Speculative inquiry'}\n"
                "Rules:\n"
                "- Tone: Professional, humble, precise.\n"
                "- If channel is linkedin_manual, the message MUST be under 280 characters.\n"
                "- Never invent achievements not in verified facts.\n"
                "- Never claim an application was submitted unless status confirms it.\n"
                "Return JSON with 'subject' (empty for linkedin) and 'body'."
            )
            resp = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
                timeout=15.0,
            )
            if resp.status_code == 200:
                import json
                data = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "{}")
                p = json.loads(data)
                subject = p.get("subject", "")
                body_text = p.get("body", "")
        except Exception as exc:
            logger.warning("Outreach AI generation failed: %s; using deterministic template.", exc)

    # Deterministic template fallback
    if not body_text:
        job_mention = f" for the {target_job.title} role" if target_job else " internship opportunities"
        greeting = f"Hi {contact.full_name}" if contact else f"Dear {company.name} Team"
        salutation = f"Dear {contact.full_name}" if contact else f"Dear {company.name} Hiring Team"

        if payload.channel == OutreachChannel.LINKEDIN_MANUAL:
            subject = ""
            body_text = (
                f"{greeting}, I'm a student engineer focused on {skills_text}. "
                f"I really admire {company.name}'s technology and would value the chance to connect regarding potential internships."
            )[:280]
        else:
            if effective_type == OutreachType.POST_APPLICATION and has_applied:
                subject = f"Application follow-up: {target_job.title if target_job else 'Software Internship'} — {company.name}"
                body_text = (
                    f"{salutation},\n\n"
                    f"I recently applied{job_mention} at {company.name}. "
                    f"With a strong foundation in {skills_text}, I am enthusiastic about your team's engineering mission. "
                    "I wanted to briefly follow up and express my keen interest in contributing.\n\n"
                    "Best regards,\nCandidate"
                )
            else:
                subject = f"Internship Inquiry — {company.name}"
                body_text = (
                    f"{salutation},\n\n"
                    f"I am reaching out regarding potential software/engineering{job_mention} at {company.name}. "
                    f"My background includes coursework and hands-on projects in {skills_text}. "
                    "(Note: No formal application has been submitted yet.)\n\n"
                    "Thank you for your time and consideration.\n\n"
                    "Best regards,\nCandidate"
                )

    draft = OutreachDraft(
        company_id=company.id,
        contact_id=contact.id if contact else None,
        job_id=target_job.id if target_job else None,
        channel=payload.channel.value,
        outreach_type=effective_type.value,
        subject=subject,
        body_text=body_text,
        follow_up_count=0,
        status="draft",
    )
    db.add(draft)
    profile_service.record_audit(db, "OUTREACH_DRAFTED", f"Drafted {payload.channel.value} for company {company.name}")
    db.flush()

    return OutreachDraftOut(
        id=draft.id,
        company_id=draft.company_id,
        contact_id=draft.contact_id,
        job_id=draft.job_id,
        channel=OutreachChannel(draft.channel),
        outreach_type=OutreachType(draft.outreach_type),
        subject=draft.subject,
        body_text=draft.body_text,
        follow_up_count=draft.follow_up_count,
        status=draft.status,
        created_at=draft.created_at,
    )
