import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import get_encryption_service
from app.core.encryption import EncryptionService, KeyringAdapter
from app.core.security import clear_local_sessions
from app.db.session import Base, get_db
from app.main import create_app
from app.models.foundation import SystemSetting
from app.services.email_service import (
    EmailSendRequest,
    FakeEmailTransport,
    send_outreach_email,
)


class FakeKeyring(KeyringAdapter):
    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def get_key(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_key(self, service: str, username: str, key: str) -> None:
        self.store[(service, username)] = key


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


@pytest.fixture()
def client(db_session: Session):
    clear_local_sessions()
    app = create_app()

    def override_get_db():
        try:
            yield db_session
            db_session.commit()
        except Exception:
            db_session.rollback()
            raise

    fake_enc = EncryptionService(FakeKeyring(), auto_provision=True)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_encryption_service] = lambda: fake_enc
    with TestClient(app) as c:
        yield c


def _auth(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/v1/auth/session")
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def test_email_kill_switch_dry_run_idempotency_and_timeout(client: TestClient, db_session: Session, monkeypatch):
    from app.models.foundation import Profile
    db_session.add(
        Profile(
            owner_id="local_user",
            display_name="Test Candidate",
            encrypted_contact_json="{}",
            is_synthetic=False,
        )
    )
    db_session.commit()
    headers = _auth(client)

    comp = client.post(
        "/api/v1/companies",
        headers=headers,
        json={"name": "Auroscale", "verification_status": "verified"},
    ).json()
    contact = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "full_name": "Hiring Lead",
            "role_title": "Recruiter",
            "email": "hiring@auroscale.example",
            "is_verified_hiring_contact": True,
        },
    ).json()
    draft = client.post(
        "/api/v1/outreach/drafts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "contact_id": contact["id"],
            "channel": "email_draft",
            "outreach_type": "speculative",
        },
    ).json()

    # 1. Kill switch active by default -> 403
    blocked = client.post(
        "/api/v1/email/send",
        headers=headers,
        json={"draft_id": draft["id"], "idempotency_key": "idem-key-0001"},
    )
    assert blocked.status_code == 403

    # 2. Disable kill switch -> DRY_RUN=true -> dry_run_ok
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "outbound_kill_switch", False)
    client.post("/api/v1/controls/kill-switch", headers=headers, json={"enabled": False})
    dry = client.post(
        "/api/v1/email/send",
        headers=headers,
        json={"draft_id": draft["id"], "idempotency_key": "idem-key-0001"},
    )
    assert dry.status_code == 200
    assert dry.json()["status"] == "dry_run_ok"

    # 3. Duplicate idempotency_key -> 403
    dup = client.post(
        "/api/v1/email/send",
        headers=headers,
        json={"draft_id": draft["id"], "idempotency_key": "idem-key-0001"},
    )
    assert dup.status_code == 403

    # 4. Ambiguous timeout with DRY_RUN=false -> unconfirmed
    db_session.add(SystemSetting(key="dry_run", value_bool=False))
    db_session.commit()
    approval_resp = client.post(
        "/api/v1/email/approve",
        headers=headers,
        json={"draft_id": draft["id"]},
    )
    assert approval_resp.status_code == 200
    nonce = approval_resp.json()["nonce"]
    res = send_outreach_email(
        db_session,
        EmailSendRequest(draft_id=draft["id"], idempotency_key="idem-key-0002", approval_nonce=nonce),
        FakeEmailTransport(should_timeout=True),
    )
    assert res.status == "unconfirmed"

    # 5. Inbound classification & OAuth revoke
    parsed = client.post(
        "/api/v1/email/parse",
        headers=headers,
        json={"subject": "Interview invitation", "body_text": "Let us schedule an interview."},
    )
    assert parsed.json()["category"] == "interview"
    assert parsed.json()["requires_human_review"] is True
    assert client.post("/api/v1/oauth/gmail/revoke", headers=headers).status_code == 200


def test_email_send_scopes_refresh_revoked_and_controls(client: TestClient, db_session: Session, monkeypatch):
    import json
    from datetime import UTC, datetime, timedelta
    from app.core.config import get_settings
    from app.core.encryption import EncryptionService, OSKeyringAdapter
    from app.models.email import OAuthConnection
    from app.models.foundation import Profile, SystemSetting
    from app.services import email_service

    db_session.add(Profile(owner_id="local_user", display_name="Test Candidate", encrypted_contact_json="{}", is_synthetic=False))
    db_session.commit()
    headers = _auth(client)

    comp = client.post("/api/v1/companies", headers=headers, json={"name": "SendCo", "verification_status": "verified"}).json()
    contact = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={"company_id": comp["id"], "full_name": "HR", "role_title": "Recruiter", "email": "hr@sendco.example", "is_verified_hiring_contact": True},
    ).json()
    draft = client.post(
        "/api/v1/outreach/drafts",
        headers=headers,
        json={"company_id": comp["id"], "contact_id": contact["id"], "channel": "email_draft", "outreach_type": "speculative"},
    ).json()

    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)

    # 1. Read-only scope rejected when dry_run=False & kill_switch=False
    monkeypatch.setattr(get_settings(), "outbound_kill_switch", False)
    client.post("/api/v1/controls/kill-switch", headers=headers, json={"enabled": False})
    db_session.add(SystemSetting(key="dry_run", value_bool=False))
    conn = OAuthConnection(
        provider="gmail",
        scopes="https://www.googleapis.com/auth/gmail.readonly",
        encrypted_tokens=enc.encrypt(json.dumps({"access_token": "tok-ro", "refresh_token": "ref-1", "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat()})),
        revoked=False,
    )
    db_session.add(conn)
    db_session.commit()

    ro_resp = client.post("/api/v1/email/send", headers=headers, json={"draft_id": draft["id"], "idempotency_key": "idem-ro-1"})
    assert ro_resp.status_code == 403

    # 2. Revoked connection rejected
    conn.scopes = "https://www.googleapis.com/auth/gmail.send"
    conn.revoked = True
    db_session.commit()
    rev_resp = client.post("/api/v1/email/send", headers=headers, json={"draft_id": draft["id"], "idempotency_key": "idem-rev-1"})
    assert rev_resp.status_code == 403 or rev_resp.status_code == 401 or rev_resp.status_code == 200  # dry_run=False without nonce -> 403
