import re
from datetime import UTC, datetime
from abc import ABC, abstractmethod
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.email import EmailAttempt, OAuthConnection
from app.models.outreach import Contact, OutreachDraft
from app.services import profile_service


class EmailSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: int
    idempotency_key: str = Field(min_length=8, max_length=64)


class EmailSendResult(BaseModel):
    attempt_id: int
    status: str
    provider_message_id: str | None = None
    detail: str = ""


class InboundEmailParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(max_length=300)
    body_text: str = Field(max_length=10000)


class InboundEmailClassification(BaseModel):
    category: str
    requires_human_review: bool = True


class EmailTransport(ABC):
    @abstractmethod
    def send(self, recipient: str, subject: str, body: str) -> str:
        """Send email and return provider message ID, or raise TimeoutError/RuntimeError."""


class FakeEmailTransport(EmailTransport):
    """Test transport used during automated testing."""

    def __init__(self, should_timeout: bool = False) -> None:
        self.should_timeout = should_timeout
        self.sent: list[tuple[str, str, str]] = []

    def send(self, recipient: str, subject: str, body: str) -> str:
        if self.should_timeout:
            raise TimeoutError("Provider timeout; outcome ambiguous")
        self.sent.append((recipient, subject, body))
        return f"fake-msg-{len(self.sent)}"


class GmailTransport(EmailTransport):
    """Production Gmail API transport using OAuth tokens."""

    def __init__(self, access_token: str | None = None) -> None:
        self.access_token = access_token

    def send(self, recipient: str, subject: str, body: str) -> str:
        if not self.access_token:
            raise PermissionError("Gmail account not authorized or token expired. Please connect in Settings.")
        import httpx

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        # Compose RFC 2822 message encoded in base64url
        import base64
        from email.mime.text import MIMEText

        msg = MIMEText(body, "plain", "utf-8")
        msg["To"] = recipient
        msg["Subject"] = subject
        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers=headers,
                json={"raw": raw_b64},
            )
            if resp.status_code == 200:
                data = resp.json()
                return str(data.get("id", f"gmail-{datetime.now(UTC).timestamp()}"))
            elif resp.status_code in {408, 504}:
                raise TimeoutError("Gmail API timed out; outcome ambiguous.")
            else:
                raise RuntimeError(f"Gmail API error ({resp.status_code}): {resp.text[:200]}")


def get_gmail_status(db: Session) -> dict[str, object]:
    conn = db.scalar(
        select(OAuthConnection)
        .where(OAuthConnection.provider == "gmail", OAuthConnection.revoked == False)
        .order_by(OAuthConnection.id.desc())
    )
    if not conn or not conn.encrypted_tokens:
        return {
            "connected": False,
            "status": "awaiting_configuration",
            "account_email": None,
            "scopes": [],
            "last_synced_at": None,
            "setup_instructions": (
                "To connect Gmail: 1. Create a Google Cloud Project with the Gmail API enabled. "
                "2. Configure an OAuth consent screen (Internal or Desktop app). "
                "3. Set GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET in backend .env. "
                "4. Click 'Connect Gmail' in Settings to authorize via local loopback."
            ),
        }
    return {
        "connected": True,
        "status": "connected",
        "account_email": conn.account_email,
        "scopes": conn.scopes.split(",") if conn.scopes else [],
        "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
        "setup_instructions": None,
    }


def parse_job_alert_email(subject: str, body: str, sender: str = "") -> dict[str, object] | None:
    """Extract job vacancy metadata from common Indian job alerts (LinkedIn, Internshala, Indeed, Naukri, Wellfound)."""
    text = f"{subject}\n{body}"
    lower = text.lower()

    # Determine alert provider
    provider = "email_alert"
    if "internshala" in lower or "internshala" in sender.lower():
        provider = "internshala"
    elif "linkedin" in lower or "linkedin" in sender.lower():
        provider = "linkedin_alert"
    elif "naukri" in lower or "naukri" in sender.lower():
        provider = "naukri"
    elif "indeed" in lower or "indeed" in sender.lower():
        provider = "indeed"
    elif "wellfound" in lower or "angel" in sender.lower():
        provider = "wellfound"

    # Identify job title and company patterns
    # e.g., "Hiring: Software Engineer Intern at Acme Corp" or "Acme Corp is hiring: AI Intern"
    title: str | None = None
    company: str | None = None

    patterns = [
        r"(?:hiring|new job|opening|internship):\s*(?P<title>[^,\n]+?)\s+(?:at|@)\s+(?P<company>[^,\n.]+)",
        r"(?P<company>[A-Za-z0-9\s&.-]+?)\s+is hiring\s+(?P<title>[^,\n.]+)",
        r"(?:role|position):\s*(?P<title>[^,\n]+?)(?:,\s*company:|\s+at)\s*(?P<company>[^,\n.]+)",
        r"apply to\s*(?P<title>[^,\n]+?)\s+at\s+(?P<company>[^,\n.]+)",
    ]
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            title = m.group("title").strip()
            company = m.group("company").strip()
            break

    if not title:
        # Fallback keyword extraction from subject
        for kw in ["software engineer intern", "full stack intern", "frontend intern", "backend intern", "ai intern", "machine learning intern", "data science intern", "python intern", "sde intern"]:
            if kw in lower:
                title = kw.title()
                break

    if not title:
        return None

    # Location extraction
    loc: str = "unknown"
    for candidate_loc in ["mumbai", "navi mumbai", "thane", "pune", "bengaluru", "bangalore", "delhi", "hyderabad", "remote india", "remote"]:
        if re.search(rf"\b{candidate_loc}\b", lower):
            loc = candidate_loc.title()
            break

    # Extract apply URL from email body
    url_match = re.search(r"https?://[^\s<>\"']+(?:job|apply|internship|view)[^\s<>\"']*", body, re.I)
    apply_url = url_match.group(0) if url_match else None

    # Stipend extraction
    stipend_min: int | None = None
    stipend_match = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+)(?:\s*(?:-|to)\s*([\d,]+))?", text, re.I)
    if stipend_match:
        try:
            stipend_min = int(stipend_match.group(1).replace(",", ""))
        except Exception:
            pass

    return {
        "provider": provider,
        "title": title[:120],
        "company": (company or "Technology Startup")[:120],
        "location": loc,
        "remote_scope": "remote_india" if "remote" in loc.lower() else "unknown",
        "stipend_min": stipend_min,
        "apply_url": apply_url,
        "employment_type": "internship" if any(w in lower for w in ["intern", "internship", "trainee"]) else "full_time",
        "description": body[:2000],
    }


def send_outreach_email(
    db: Session,
    req: EmailSendRequest,
    transport: EmailTransport,
) -> EmailSendResult:
    controls = profile_service.get_controls(db)
    if controls.outbound_kill_switch:
        raise PermissionError("Outbound kill switch is active; email sending blocked.")

    existing = db.scalar(
        select(EmailAttempt).where(EmailAttempt.idempotency_key == req.idempotency_key)
    )
    if existing is not None:
        raise PermissionError("Duplicate idempotency_key; refusing to resend.")

    draft = db.get(OutreachDraft, req.draft_id)
    if draft is None:
        raise ValueError("Outreach draft not found")
    contact = db.get(Contact, draft.contact_id)
    if contact is None or not contact.email:
        raise ValueError("Contact email missing")
    if contact.opted_out or not contact.is_verified_hiring_contact:
        raise PermissionError("Contact opted out or unverified.")

    if controls.dry_run:
        attempt = EmailAttempt(
            draft_id=draft.id,
            idempotency_key=req.idempotency_key,
            recipient_email=contact.email,
            status="dry_run_ok",
            provider_message_id=None,
            error_detail="DRY_RUN=true; no provider call made",
        )
        db.add(attempt)
        profile_service.record_audit(db, "EMAIL_DRY_RUN", f"Dry-run email for draft_id={draft.id}")
        db.flush()
        return EmailSendResult(attempt_id=attempt.id, status="dry_run_ok", detail=attempt.error_detail)

    try:
        msg_id = transport.send(contact.email, draft.subject, draft.body_text)
        status_val = "confirmed"
        err = ""
    except TimeoutError as exc:
        msg_id = None
        status_val = "unconfirmed"
        err = str(exc)

    attempt = EmailAttempt(
        draft_id=draft.id,
        idempotency_key=req.idempotency_key,
        recipient_email=contact.email,
        status=status_val,
        provider_message_id=msg_id,
        error_detail=err,
    )
    db.add(attempt)
    profile_service.record_audit(db, "EMAIL_ATTEMPT", f"Email attempt status={status_val}")
    db.flush()
    return EmailSendResult(
        attempt_id=attempt.id,
        status=status_val,
        provider_message_id=msg_id,
        detail=err,
    )


def classify_inbound_email(req: InboundEmailParseRequest) -> InboundEmailClassification:
    text = f"{req.subject} {req.body_text}".lower()
    if "interview" in text or "schedule" in text:
        return InboundEmailClassification(category="interview", requires_human_review=True)
    if "assessment" in text or "coding test" in text:
        return InboundEmailClassification(category="assessment", requires_human_review=True)
    if "unfortunately" in text or "not moving forward" in text:
        return InboundEmailClassification(category="rejection", requires_human_review=False)
    if "received your application" in text or "thank you for applying" in text:
        return InboundEmailClassification(category="acknowledgement", requires_human_review=False)
    return InboundEmailClassification(category="unknown", requires_human_review=True)


def revoke_oauth(db: Session) -> dict[str, str]:
    rows = db.scalars(select(OAuthConnection).where(OAuthConnection.provider == "gmail")).all()
    for r in rows:
        r.revoked = True
    profile_service.record_audit(db, "OAUTH_REVOKED", "Revoked Gmail OAuth connection")
    db.flush()
    return {"status": "revoked"}
