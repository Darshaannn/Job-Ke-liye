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


def test_outreach_policies_and_drafting(client: TestClient):
    headers = _auth(client)

    comp = client.post(
        "/api/v1/companies",
        headers=headers,
        json={
            "name": "Rivexta",
            "official_domain": "rivexta.example",
            "verification_status": "verified",
            "evidence_summary": "Official careers page",
        },
    ).json()

    # Unverified contact -> 403
    unverified = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "full_name": "Alex Recruiter",
            "role_title": "Talent Lead",
            "email": "alex@rivexta.example",
            "is_verified_hiring_contact": False,
        },
    ).json()
    blocked = client.post(
        "/api/v1/outreach/drafts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "contact_id": unverified["id"],
            "channel": "email_draft",
            "outreach_type": "speculative",
        },
    )
    assert blocked.status_code == 403

    # Verified contact -> 201 speculative draft
    verified = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "full_name": "Priya Lead",
            "role_title": "Engineering Manager",
            "email": "priya@rivexta.example",
            "source_url": "https://rivexta.example/careers",
            "is_verified_hiring_contact": True,
        },
    ).json()
    draft = client.post(
        "/api/v1/outreach/drafts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "contact_id": verified["id"],
            "channel": "email_draft",
            "outreach_type": "speculative",
        },
    )
    assert draft.status_code == 201
    assert "No formal application has been submitted yet" in draft.json()["body_text"]

    # Opt-out blocks future drafts -> 403
    client.post(f"/api/v1/contacts/{verified['id']}/opt-out", headers=headers)
    after_opt_out = client.post(
        "/api/v1/outreach/drafts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "contact_id": verified["id"],
            "channel": "linkedin_manual",
            "outreach_type": "speculative",
        },
    )
    assert after_opt_out.status_code == 403
