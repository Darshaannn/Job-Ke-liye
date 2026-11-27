import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import get_encryption_service
from app.core.encryption import EncryptionService, KeyringAdapter, SecureStorageUnavailableError
from app.core.security import clear_local_sessions
from app.db.session import Base, get_db
from app.main import create_app
from app.models.foundation import Profile, ProfileFact


class FakeKeyringAdapter(KeyringAdapter):
    def __init__(self, initial_key: str | None = None) -> None:
        self.store: dict[tuple[str, str], str] = {}
        if initial_key is not None:
            self.store[(EncryptionService.SERVICE_NAME, EncryptionService.KEY_ACCOUNT)] = (
                initial_key
            )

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
    TestingSessionLocal = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


@pytest.fixture()
def fake_enc():
    return EncryptionService(FakeKeyringAdapter(), auto_provision=True)


@pytest.fixture()
def client(db_session: Session, fake_enc: EncryptionService):
    clear_local_sessions()
    app = create_app()

    def override_get_db():
        try:
            yield db_session
            db_session.commit()
        except Exception:
            db_session.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_encryption_service] = lambda: fake_enc
    with TestClient(app) as c:
        yield c


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/v1/auth/session")
    assert resp.status_code == 200
    csrf = resp.json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def test_health_endpoints(client: TestClient):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_unauthorized_and_origin_csrf_rejection(client: TestClient):
    # No session -> 401
    assert client.get("/api/v1/profile").status_code == 401

    # Valid session, missing CSRF on mutation -> 403
    client.post("/api/v1/auth/session")
    resp = client.post("/api/v1/controls/discovery", json={"enabled": True})
    assert resp.status_code == 403

    # Untrusted Origin -> 403
    resp = client.post(
        "/api/v1/auth/session",
        headers={"Origin": "https://evil.example.com"},
    )
    assert resp.status_code == 403


def test_profile_preferences_revision_and_encryption(client: TestClient, db_session: Session):
    headers = _auth_headers(client)

    # Initial synthetic profile
    p1 = client.get("/api/v1/profile", headers=headers).json()
    assert p1["is_synthetic"] is True
    assert p1["revision"] == 1

    # Update profile with sensitive test value
    secret_email = "secret.candidate.999@example.invalid"
    p2 = client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "display_name": "Test Candidate",
            "contact": {"email": secret_email, "phone": "9999988888", "city": "Mumbai"},
            "is_synthetic": True,
        },
    )
    assert p2.status_code == 200
    assert p2.json()["revision"] == 2

    # Verify plaintext secret is NOT stored in DB
    raw_row = db_session.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    assert raw_row is not None
    assert secret_email not in raw_row.encrypted_contact_json
    assert "9999988888" not in raw_row.encrypted_contact_json

    # Invalid role enum rejected
    bad_pref = client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "target_roles": ["invalid_role"],
            "min_stipend_amount": 7000,
            "stipend_currency": "INR",
            "stipend_period": "monthly",
            "flag_unknown_stipend": True,
            "allowed_locations": ["remote_india"],
            "daily_application_limit": 3,
        },
    )
    assert bad_pref.status_code == 422


def test_facts_export_and_delete(client: TestClient, db_session: Session):
    headers = _auth_headers(client)

    fact_resp = client.post(
        "/api/v1/facts",
        headers=headers,
        json={
            "category": "skill",
            "fact_key": "python",
            "value": "FastAPI and SQLAlchemy 2",
            "source": "user",
            "status": "verified",
        },
    )
    assert fact_resp.status_code == 201
    fact_id = fact_resp.json()["id"]

    raw_fact = db_session.scalar(select(ProfileFact).where(ProfileFact.id == fact_id))
    assert raw_fact is not None
    assert "FastAPI" not in raw_fact.encrypted_value

    exported = client.get("/api/v1/export", headers=headers)
    assert exported.status_code == 200
    data = json.loads(exported.text)
    assert len(data["facts"]) >= 2

    deleted = client.delete("/api/v1/delete", headers=headers)
    assert deleted.status_code == 204


def test_missing_key_fails_closed():
    empty_keyring = FakeKeyringAdapter(initial_key=None)
    with pytest.raises(SecureStorageUnavailableError):
        EncryptionService(empty_keyring, auto_provision=False)


def test_env_is_gitignored():
    gitignore = Path(".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore.splitlines()
