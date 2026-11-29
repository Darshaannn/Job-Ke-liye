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
from app.models.matching import Job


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


def test_manual_handoff_and_synthetic_demo_execution(client: TestClient, db_session: Session):
    headers = _auth(client)
    # Configure non-synthetic profile so package creation gate passes
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "display_name": "Verified Candidate",
            "contact": {"email": "verified@example.com", "phone": "9876543210", "city": "Mumbai"},
            "is_synthetic": False,
        },
    )
    job = Job(
        canonical_hash="app-job-1",
        company_name="Better",
        title="Backend Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_hybrid",
        stipend_min=15000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="Python FastAPI",
    )
    db_session.add(job)
    db_session.commit()

    pkg = client.post(
        "/api/v1/packages",
        headers=headers,
        json={"job_id": job.id, "resume_text": "Resume v1"},
    ).json()
    app_1 = client.post(
        f"/api/v1/packages/{pkg['id']}/approve",
        headers=headers,
        json={"payload_hash": pkg["payload_hash"], "attachment_hash": pkg["attachment_hash"]},
    ).json()

    # Manual handoff on LinkedIn -> handed_off
    manual = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-0001",
            "source_name": "linkedin",
            "manual_confirmed": False,
        },
    )
    assert manual.status_code == 200
    assert manual.json()["status"] == "handed_off"
    assert manual.json()["source_capability"] == "MANUAL"

    # Replaying consumed nonce -> 403
    replay = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-0002",
            "source_name": "linkedin",
        },
    )
    assert replay.status_code == 403

    # Re-approve and run synthetic_demo with kill_switch=False & dry_run=False
    app_2 = client.post(
        f"/api/v1/packages/{pkg['id']}/approve",
        headers=headers,
        json={"payload_hash": pkg["payload_hash"], "attachment_hash": pkg["attachment_hash"]},
    ).json()
    client.post("/api/v1/controls/kill-switch", headers=headers, json={"enabled": False})
    db_session.add(SystemSetting(key="dry_run", value_bool=False))
    db_session.commit()

    demo = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_2["nonce"],
            "idempotency_key": "exec-key-0003",
            "source_name": "synthetic_demo",
        },
    )
    assert demo.status_code == 200
    assert demo.json()["status"] == "confirmed"
    assert demo.json()["receipt_id"].startswith("demo-receipt-")
