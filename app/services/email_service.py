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
    def __init__(self, should_timeout: bool = False) -> None:
        self.should_timeout = should_timeout
        self.sent: list[tuple[str, str, str]] = []

    def send(self, recipient: str, subject: str, body: str) -> str:
        if self.should_timeout:
            raise TimeoutError("Provider timeout; outcome ambiguous")
        self.sent.append((recipient, subject, body))
        return f"fake-msg-{len(self.sent)}"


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
