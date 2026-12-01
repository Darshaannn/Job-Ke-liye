"""Isolated regression tests for Checkpoint 2: legacy ATS retirement & active vs history counts."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import get_encryption_service
from app.core.encryption import EncryptionService, KeyringAdapter
from app.db.session import Base, get_db
from app.main import app
from app.models.discovery import Source, Task
from app.models.matching import Job, Match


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


def test_legacy_ats_scan_endpoints_retired(client: TestClient, db_session: Session):
    headers = _auth(client)

    r1 = client.post(
        "/api/v1/discovery/scan",
        headers=headers,
        json={"source": "greenhouse", "board_token": "vercel"},
    )
    assert r1.status_code == 410
    assert r1.json()["detail"]["code"] == "LEGACY_ATS_RETIRED"

    r2 = client.post("/api/v1/discovery/scan-all", headers=headers)
    assert r2.status_code == 410
    assert r2.json()["detail"]["code"] == "LEGACY_ATS_RETIRED"

    # Verify no discovery_scan task was enqueued
    queued = db_session.query(Task).filter(Task.task_type == "discovery_scan").count()
    assert queued == 0


def test_archived_closed_and_approved_counts_consistency(client: TestClient, db_session: Session):
    headers = _auth(client)

    # 1. Active eligible job
    active_job = Job(
        canonical_hash="cp2-active-1",
        company_name="ActiveCo",
        title="Software Engineer Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_hybrid",
        stipend_min=15000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="Python FastAPI",
        is_archived=False,
        is_closed=False,
    )
    # 2. Archived legacy job
    archived_job = Job(
        canonical_hash="cp2-arch-1",
        company_name="LegacyCo",
        title="Senior Manager",
        employment_type="full_time",
        location_text="London",
        remote_scope="uk_only",
        description_text="Management",
        is_archived=True,
        is_closed=False,
    )
    # 3. Closed job
    closed_job = Job(
        canonical_hash="cp2-closed-1",
        company_name="ClosedCo",
        title="Backend Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_onsite",
        description_text="Python",
        is_archived=False,
        is_closed=True,
    )
    # 4. Preserved approved job flagged for revalidation
    approved_job = Job(
        canonical_hash="cp2-appr-1",
        company_name="ApprovedCo",
        title="AI Intern",
        employment_type="internship",
        location_text="Remote",
        remote_scope="unknown",
        description_text="AI",
        is_archived=False,
        is_closed=False,
    )
    db_session.add_all([active_job, archived_job, closed_job, approved_job])
    db_session.flush()

    valid_expl = '{"matched_fact_ids":[],"matched_skills":[],"gaps":[],"unknowns":[],"exclusion_reasons":[],"evidence_snippets":[],"dimension_scores":{},"tfidf_similarity":0.0}'
    m_active = Match(
        owner_id="local_user",
        job_id=active_job.id,
        profile_revision=1,
        eligibility_status="eligible",
        fit_score=0.9,
        explanation_json=valid_expl,
    )
    m_arch = Match(
        owner_id="local_user",
        job_id=archived_job.id,
        profile_revision=1,
        eligibility_status="excluded",
        fit_score=0.1,
        explanation_json=valid_expl,
    )
    m_closed = Match(
        owner_id="local_user",
        job_id=closed_job.id,
        profile_revision=1,
        eligibility_status="eligible",
        fit_score=0.8,
        explanation_json=valid_expl,
    )
    m_appr = Match(
        owner_id="local_user",
        job_id=approved_job.id,
        profile_revision=1,
        eligibility_status="excluded",
        fit_score=0.7,
        explanation_json=valid_expl,
        candidate_decision="approved",
        requires_revalidation=True,
    )
    db_session.add_all([m_active, m_arch, m_closed, m_appr])
    db_session.commit()

    # Inbox default excludes archived and closed
    inbox = client.get("/api/v1/matches?page=1&page_size=25", headers=headers).json()
    inbox_job_ids = {item["job_id"] for item in inbox["items"]}
    assert active_job.id in inbox_job_ids
    assert archived_job.id not in inbox_job_ids
    assert closed_job.id not in inbox_job_ids

    # Dashboard summary counts match active discovery, while preserving approved
    assert inbox["counts"]["approved"] >= 1
    summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["counts"]["eligible"] == 1


def test_verify_sources_skips_archived_boards(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    headers = _auth(client)
    archived_src = Source(
        name="greenhouse:qa-retired",
        board_identifier="qa-retired",
        company_name="QA Retired",
        enabled=False,
        is_archived=True,
    )
    db_session.add(archived_src)
    db_session.commit()

    called_boards: list[tuple[str, str]] = []

    def _mock_verify(provider: str, board: str) -> dict[str, object]:
        called_boards.append((provider, board))
        return {"status": "verified", "count": 0, "notes": "ok"}

    monkeypatch.setattr("app.services.discovery_service.verify_ats_source", _mock_verify)

    resp = client.post("/api/v1/sources/verify", headers=headers)
    assert resp.status_code == 200
    assert ("greenhouse", "qa-retired") not in called_boards
