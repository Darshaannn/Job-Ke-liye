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


def _setup_job_pkg(client: TestClient, db_session: Session, headers: dict[str, str], **job_kwargs):
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "display_name": "Verified Candidate",
            "contact": {"email": "verified@example.com", "phone": "9876543210", "city": "Mumbai"},
            "is_synthetic": False,
        },
    )
    apply_url = job_kwargs.pop("apply_url", "https://internshala.com/internship/detail/1")
    job = Job(
        canonical_hash=job_kwargs.pop("canonical_hash", f"hash-{id(job_kwargs)}"),
        company_name="Acme Tech",
        title="Backend Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_hybrid",
        stipend_min=15000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="Python FastAPI",
        **job_kwargs,
    )
    db_session.add(job)
    db_session.flush()
    if apply_url is not None:
        db_session.add(JobOccurrence(job_id=job.id, source_id=1, external_job_id=f"ext-{job.id}", apply_url=apply_url))
    db_session.commit()
    pkg = client.post("/api/v1/packages", headers=headers, json={"job_id": job.id, "resume_text": "Resume v1"}).json()
    app_1 = client.post(
        f"/api/v1/packages/{pkg['id']}/approve",
        headers=headers,
        json={"payload_hash": pkg["payload_hash"], "attachment_hash": pkg["attachment_hash"]},
    ).json()
    return pkg["id"], app_1["nonce"]


def test_archived_closed_expired_rejected(client: TestClient, db_session: Session):
    from datetime import UTC, datetime, timedelta
    headers = _auth(client)

    for idx, kwargs in enumerate([
        {"canonical_hash": "arch-1", "is_archived": True},
        {"canonical_hash": "closed-1", "is_closed": True},
        {"canonical_hash": "exp-1", "application_deadline": datetime.now(UTC) - timedelta(days=1)},
    ]):
        pkg_id, nonce = _setup_job_pkg(client, db_session, headers, **kwargs)
        resp = client.post(
            "/api/v1/applications/execute",
            headers=headers,
            json={"package_id": pkg_id, "approval_nonce": nonce, "idempotency_key": f"idem-stat-{idx}"},
        )
        assert resp.status_code == 403


def test_deceptive_unknown_missing_url_rejected_and_assisted_works(client: TestClient, db_session: Session):
    headers = _auth(client)

    for idx, url in enumerate([
        "https://internshala.com.evil.example/apply",
        "https://unknown-site.example/apply",
        None,
    ]):
        pkg_id, nonce = _setup_job_pkg(client, db_session, headers, canonical_hash=f"url-{idx}", apply_url=url)
        resp = client.post(
            "/api/v1/applications/execute",
            headers=headers,
            json={"package_id": pkg_id, "approval_nonce": nonce, "idempotency_key": f"idem-url-{idx}"},
        )
        assert resp.status_code == 403

    pkg_id, nonce = _setup_job_pkg(
        client,
        db_session,
        headers,
        canonical_hash="gh-1",
        apply_url="https://boards.greenhouse.io/acme/jobs/123",
    )
    assisted = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={"package_id": pkg_id, "approval_nonce": nonce, "idempotency_key": "idem-gh-1"},
    )
    assert assisted.status_code == 200
    data = assisted.json()
    assert data["source_capability"] == "ASSISTED"
    assert data["proof_kind"] == "assisted_handoff"
    assert data["receipt_id"] is None


def test_conflicting_links_expired_closed_and_historical_confirm(client: TestClient, db_session: Session):
    headers = _auth(client)

    # 1. expired_closed rejected for new handoff, but historical manual_confirmed=True allowed
    pkg_id, nonce = _setup_job_pkg(
        client,
        db_session,
        headers,
        canonical_hash="exp-closed-1",
        verification_status="expired_closed",
    )
    blocked = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={"package_id": pkg_id, "approval_nonce": nonce, "idempotency_key": "idem-exp-closed-1"},
    )
    assert blocked.status_code == 403

    hist = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={
            "package_id": pkg_id,
            "approval_nonce": nonce,
            "idempotency_key": "idem-exp-closed-hist",
            "manual_confirmed": True,
        },
    )
    assert hist.status_code == 200
    assert hist.json()["status"] == "confirmed"

    # 2. Two conflicting links -> 403 (approval preserved)
    pkg2, nonce2 = _setup_job_pkg(client, db_session, headers, canonical_hash="conflict-1")
    job2 = db_session.query(Job).filter(Job.canonical_hash == "conflict-1").one()
    db_session.add(
        JobOccurrence(
            job_id=job2.id,
            source_id=1,
            external_job_id="ext-conflict-2",
            apply_url="https://internshala.com/internship/detail/different-999",
        )
    )
    db_session.commit()
    conflict = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={"package_id": pkg2, "approval_nonce": nonce2, "idempotency_key": "idem-conflict-1"},
    )
    assert conflict.status_code == 403

    # 3. Two occurrences with the same valid link -> 200
    pkg3, nonce3 = _setup_job_pkg(client, db_session, headers, canonical_hash="same-link-1")
    job3 = db_session.query(Job).filter(Job.canonical_hash == "same-link-1").one()
    db_session.add(
        JobOccurrence(
            job_id=job3.id,
            source_id=1,
            external_job_id="ext-same-2",
            apply_url="https://internshala.com/internship/detail/1",
        )
    )
    db_session.commit()
    same_ok = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={"package_id": pkg3, "approval_nonce": nonce3, "idempotency_key": "idem-same-1"},
    )
    assert same_ok.status_code == 200
    assert same_ok.json()["status"] == "handed_off"


def test_stale_revisions_and_missing_url_on_known_platform(client: TestClient, db_session: Session):
    from app.models.foundation import Profile
    from app.models.application import ApplicationAttempt

    headers = _auth(client)

    # 1. Missing URL on a known discovery platform -> 403
    pkg_id, nonce = _setup_job_pkg(
        client,
        db_session,
        headers,
        canonical_hash="known-plat-no-url",
        source_platform="internshala",
        apply_url=None,
    )
    resp = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={"package_id": pkg_id, "approval_nonce": nonce, "idempotency_key": "idem-no-url-known"},
    )
    assert resp.status_code == 403

    # 2. Stale candidate revision -> 403
    pkg2, nonce2 = _setup_job_pkg(client, db_session, headers, canonical_hash="stale-rev-1")
    prof = db_session.query(Profile).filter(Profile.owner_id == "local_user").one()
    prof.revision = prof.revision + 1
    db_session.commit()

    stale = client.post(
        "/api/v1/applications/execute",
        headers=headers,
        json={"package_id": pkg2, "approval_nonce": nonce2, "idempotency_key": "idem-stale-rev-1"},
    )
    assert stale.status_code == 403
    assert db_session.query(ApplicationAttempt).count() == 0


def test_display_endpoints_apply_url_rules(client: TestClient, db_session: Session):
    from app.models.matching import Match
    from app.services.matching_service import MatchExplanation
    exp_json = MatchExplanation(
        matched_fact_ids=[], matched_skills=[], gaps=[], unknowns=[],
        exclusion_reasons=[], evidence_snippets=[], dimension_scores={}, tfidf_similarity=0.0,
    ).model_dump_json()

    headers = _auth(client)
    cases = [
        ("disp-conflict", ["https://internshala.com/internship/detail/1", "https://internshala.com/internship/detail/2"], ""),
        ("disp-identical", ["https://internshala.com/internship/detail/1", "  https://internshala.com/internship/detail/1  "], "https://internshala.com/internship/detail/1"),
        ("disp-blank-plus", ["", "   ", "https://internshala.com/internship/detail/2"], "https://internshala.com/internship/detail/2"),
        ("disp-unsupported", ["https://unknown-site.example/apply"], ""),
    ]
    for idx, (chash, urls, expected) in enumerate(cases):
        job = Job(
            canonical_hash=chash,
            company_name="Acme",
            title=f"Intern {idx}",
            employment_type="internship",
            location_text="Mumbai",
            remote_scope="mumbai_hybrid",
            description_text="Python",
        )
        db_session.add(job)
        db_session.flush()
        db_session.add(Match(job_id=job.id, profile_revision=1, eligibility_status="eligible", fit_score=80.0, candidate_decision="approved", explanation_json=exp_json))
        for j, u in enumerate(urls):
            db_session.add(JobOccurrence(job_id=job.id, source_id=1, external_job_id=f"{chash}-{j}", apply_url=u))
        db_session.commit()

        det = client.get(f"/api/v1/jobs/{job.id}/details", headers=headers)
        assert det.status_code == 200
        assert det.json()["apply_url"] == expected

    m_resp = client.get("/api/v1/matches?eligibility=eligible", headers=headers)
    assert m_resp.status_code == 200
    by_hash = {item["job_title"]: item["apply_url"] for item in m_resp.json()["items"]}
    assert by_hash["Intern 0"] == ""
    assert by_hash["Intern 1"] == "https://internshala.com/internship/detail/1"
    assert by_hash["Intern 2"] == "https://internshala.com/internship/detail/2"
    assert by_hash["Intern 3"] == ""

    q_resp = client.get("/api/v1/queue/matches", headers=headers)
    assert q_resp.status_code == 200
    q_by_title = {item["job_title"]: item["apply_url"] for item in q_resp.json()}
    assert q_by_title["Intern 0"] == ""
    assert q_by_title["Intern 1"] == "https://internshala.com/internship/detail/1"
    assert q_by_title["Intern 2"] == "https://internshala.com/internship/detail/2"
    assert q_by_title["Intern 3"] == ""
