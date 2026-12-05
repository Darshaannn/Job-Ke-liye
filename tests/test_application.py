import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.models.discovery import JobOccurrence
from app.models.matching import Job


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(db_session: Session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _auth(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/v1/auth/session")
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def test_cp01_b01_application_handoff_and_confirmation(client: TestClient, db_session: Session):
    headers = _auth(client)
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
        canonical_hash="app-job-internshala-1",
        company_name="Acme Tech",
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
    db_session.flush()

    occ = JobOccurrence(
        job_id=job.id,
        source_id=1,
        external_job_id="internshala-123",
        apply_url="https://internshala.com/internship/detail/backend-intern-123",
    )
    db_session.add(occ)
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

    # 1. Synthetic execution rejected
    syn = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-syn-01",
            "source_name": "synthetic_demo",
            "manual_confirmed": False,
        },
    )
    assert syn.status_code == 403

    # 2. Mismatched client source rejected (does not consume approval)
    mismatch = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-mis-01",
            "source_name": "linkedin",
            "manual_confirmed": False,
        },
    )
    assert mismatch.status_code == 403

    # 3. Frontend request without source_name resolves internshala & performs manual handoff
    handoff = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-hand-01",
            "manual_confirmed": False,
        },
    )
    assert handoff.status_code == 200
    h_data = handoff.json()
    assert h_data["status"] == "handed_off"
    assert h_data["proof_kind"] == "manual_handoff"
    assert h_data["source_capability"] == "MANUAL"

    # 4. Explicit manual confirmation using same preserved approval -> confirmed
    confirm = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-conf-01",
            "manual_confirmed": True,
        },
    )
    assert confirm.status_code == 200
    c_data = confirm.json()
    assert c_data["status"] == "confirmed"
    assert c_data["proof_kind"] == "user_reported"

    # 5. Duplicate confirmation prevented
    dup = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg["id"],
            "approval_nonce": app_1["nonce"],
            "idempotency_key": "exec-key-dup-01",
            "manual_confirmed": True,
        },
    )
    assert dup.status_code == 403
