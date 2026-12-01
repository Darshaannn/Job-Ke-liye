"""Isolated regression tests for Checkpoints 3 & 4: Gmail OAuth, scoped sync, MIME/HTML parsing, and mapping."""

import base64
from datetime import UTC, datetime, timedelta
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import get_encryption_service
from app.core.encryption import EncryptionService, KeyringAdapter
from app.db.session import Base, get_db
from app.main import app
from app.models.email import GmailSyncState, OAuthConnection, ProcessedGmailMessage
from app.services import discovery_service, email_service
from app.services.alert_parser import (
    ParsedVacancy,
    detect_sender_platform,
    extract_mime_content,
    is_promotional_email,
    parse_job_alert_email_multi,
)


class _FakeKeyring(KeyringAdapter):
    def __init__(self) -> None:
        self._key: str | None = "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE="

    def get_key(self, service: str, account: str) -> str | None:
        return self._key

    def set_key(self, service: str, account: str, value: str) -> None:
        self._key = value


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.services.scheduler.start_scheduler", lambda: None)
    monkeypatch.setattr("app.services.scheduler.stop_scheduler", lambda: None)
    monkeypatch.setattr(
        "app.core.encryption.OSKeyringAdapter",
        lambda: _FakeKeyring(),
    )

    def _override_get_db():
        yield db_session

    def _override_enc():
        return EncryptionService(_FakeKeyring(), auto_provision=False)

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_encryption_service] = _override_enc
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _auth(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/v1/auth/session")
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def test_gmail_missing_credentials_and_oauth_denial(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    headers = _auth(client)
    monkeypatch.setenv("GMAIL_CLIENT_ID", "")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "")
    from app.core.config import get_settings
    get_settings.cache_clear()

    st = client.get("/api/v1/oauth/gmail/status", headers=headers).json()
    assert st["connected"] is False
    assert st["status"] == "configuration_required"

    denied = client.get("/api/v1/oauth/gmail/callback?error=access_denied&state=abc")
    assert denied.status_code == 400
    assert denied.json()["detail"]["code"] == "OAUTH_DENIED"


def test_gmail_scope_normalization_and_state_validation(db_session: Session):
    assert email_service._normalize_scopes("https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/userinfo.email") == [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/userinfo.email",
    ]
    # Expired state
    email_service._OAUTH_PENDING_STATES["exp-state"] = ("verifier", datetime.now(UTC) - timedelta(minutes=1))
    with pytest.raises(PermissionError):
        email_service.exchange_gmail_code(db_session, "code123", "exp-state")


def test_html_only_nested_mime_and_multi_vacancy_parsing():
    html = """
    <html><head><style>.x{color:red}</style><script>alert(1)</script></head><body>
    <p>Software Engineer Intern at Acme Labs - ₹15,000/month in Mumbai (Hybrid)
    <a href="https://internshala.com/internship/detail/acmelabs-101">Apply</a></p>
    <p>Backend Python Intern at Beta Corp - ₹12,000/month Remote
    <a href="https://internshala.com/internship/detail/betacorp-202">Apply</a></p>
    <a href="https://internshala.com/unsubscribe?id=1">Unsubscribe</a>
    </body></html>
    """
    b64_html = base64.urlsafe_b64encode(html.encode("utf-8")).decode("ascii").rstrip("=")
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {
                "mimeType": "multipart/alternative",
                "parts": [{"mimeType": "text/html", "body": {"data": b64_html}}],
            }
        ],
    }
    text, links = extract_mime_content(payload)
    assert "alert(1)" not in text
    assert all("unsubscribe" not in href for href, _ in links)
    assert len(links) == 2

    vacancies = parse_job_alert_email_multi(
        subject="New Internships",
        body_text=text,
        html_links=links,
        sender="Internshala Alerts <alerts@internshala.com>",
        gmail_message_id="msg-1",
        gmail_thread_id="thr-1",
    )
    assert len(vacancies) == 2
    assert vacancies[0].employer_name == "Acme Labs"
    assert vacancies[0].stipend_min == 15000
    assert vacancies[0].compensation_period == "monthly"
    assert vacancies[1].employer_name == "Beta Corp"
    assert vacancies[1].external_posting_id == "betacorp-202"


def test_sender_validation_and_promotional_rejection():
    assert detect_sender_platform("Naukri <alerts@naukri.com>") == "naukri"
    assert detect_sender_platform("Spoof <alerts@evil-naukri.com>") is None
    assert is_promotional_email("Complete your profile today!", "Body") is True


def test_unified_mapping_preserves_unknowns_and_rejects_missing_identity():
    # Missing employer -> None (never fabricates)
    missing = ParsedVacancy(source_platform="naukri", title="Python Intern", employer_name=None)
    assert discovery_service.convert_parsed_vacancy_to_normalized_record(missing) is None

    # Unknown employment_type & unknown stipend_period preserved
    v = ParsedVacancy(
        source_platform="naukri",
        title="Data Analyst",
        employer_name="RealCorp",
        employment_type="unknown",
        stipend_min=10000,
        currency="INR",
        compensation_period="unknown",
        description="Analyze data",
        original_posting_url="https://www.naukri.com/job-listings-12345",
    )
    rec = discovery_service.convert_parsed_vacancy_to_normalized_record(v)
    assert rec is not None
    assert rec.employment_type == "unknown"
    assert rec.stipend_period == "unknown"
    assert rec.description_text == "Analyze data"
    assert rec.original_posting_url == "https://www.naukri.com/job-listings-12345"
    assert rec.posted_at is None
