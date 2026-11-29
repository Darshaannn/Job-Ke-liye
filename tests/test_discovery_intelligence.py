"""Regression tests for Phase 2: Discovery Intelligence.
Covers:
- Employment classification (whole-word matching, senior roles vs internships)
- Unified ingestion pipeline (new jobs, duplicates, updates with shorter descriptions)
- Deduplication via stable provider + board + external_job_id
- Closed job detection after full board scan
- Strict preference matching (Mumbai vs Bangalore, Remote India vs Remote US, APAC ambiguity, freshness, duration)
"""

from datetime import UTC, datetime, timedelta
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base
from app.models.discovery import JobOccurrence, Source
from app.models.matching import Job, Match
from app.services import discovery_service, matching_service
from app.services.matching_service import EligibilityStatus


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


def test_classify_employment_type_rigor():
    # 1. Negative: Internal Communications Manager should be full_time, NOT internship!
    res = discovery_service.classify_employment_type("Internal Communications Manager", "Full Time")
    assert res == "full_time"

    # 2. Positive: Software Engineer Intern
    res = discovery_service.classify_employment_type("Software Engineer Intern", "Internship")
    assert res == "internship"

    # 3. Positive: Machine Learning Fellow
    res = discovery_service.classify_employment_type("Machine Learning Fellow", "")
    assert res == "internship"

    # 4. Negative: Senior Engineering Lead
    res = discovery_service.classify_employment_type("Senior Engineering Lead", "full_time")
    assert res == "full_time"

    # 5. Trainee
    res = discovery_service.classify_employment_type("Graduate Trainee - AI", "")
    assert res == "internship"


def test_unified_ingestion_and_updates(db_session: Session):
    # 1. Ingest initial job
    rec1 = discovery_service.NormalizedJobRecord(
        source_name="greenhouse:test_corp",
        board_identifier="test_corp",
        external_job_id="test-job-101",
        company_name="TestCorp",
        title="Python AI Intern",
        apply_url="https://testcorp.com/jobs/101",
        description_text="This is a very long initial job description with lots of information about Python and FastAPI.",
        location_text="Mumbai, India",
        remote_scope="mumbai_onsite",
        employment_type="internship",
    )
    job1, is_new, is_upd = discovery_service.ingest_job_record(db_session, rec1)
    db_session.commit()

    assert is_new is True
    assert job1.id is not None
    assert job1.title == "Python AI Intern"
    assert job1.is_closed is False

    # 2. Re-ingest with updated shorter description and changed title
    rec2 = discovery_service.NormalizedJobRecord(
        source_name="greenhouse:test_corp",
        board_identifier="test_corp",
        external_job_id="test-job-101",
        company_name="TestCorp",
        title="Python & LLM Intern",
        apply_url="https://testcorp.com/jobs/101-updated",
        description_text="Short updated description.",
        location_text="Mumbai, India",
        remote_scope="mumbai_hybrid",
        employment_type="internship",
    )
    job2, is_new2, is_upd2 = discovery_service.ingest_job_record(db_session, rec2)
    db_session.commit()

    assert is_new2 is False
    assert is_upd2 is True
    assert job2.id == job1.id
    assert job2.title == "Python & LLM Intern"
    # Verify description is updated even when shorter
    assert job2.description_text == "Short updated description."


def test_detect_and_close_missing_jobs(db_session: Session):
    # Setup source and 2 jobs
    source = Source(name="greenhouse:close_test", board_identifier="close_test", enabled=True)
    db_session.add(source)
    db_session.commit()

    rec_a = discovery_service.NormalizedJobRecord(
        source_id=source.id,
        source_name=source.name,
        board_identifier=source.board_identifier,
        external_job_id="job-a",
        company_name="CloseTest",
        title="Frontend Intern",
        description_text="React internship",
        location_text="Remote India",
    )
    rec_b = discovery_service.NormalizedJobRecord(
        source_id=source.id,
        source_name=source.name,
        board_identifier=source.board_identifier,
        external_job_id="job-b",
        company_name="CloseTest",
        title="Backend Intern",
        description_text="Python internship",
        location_text="Remote India",
    )
    job_a, _, _ = discovery_service.ingest_job_record(db_session, rec_a)
    job_b, _, _ = discovery_service.ingest_job_record(db_session, rec_b)
    db_session.commit()

    assert job_a.is_closed is False
    assert job_b.is_closed is False

    # Next scan only returns job-a; job-b was removed by company
    active_ids = {"job-a"}
    closed = discovery_service.detect_and_close_missing_jobs(db_session, source.id, active_ids)
    db_session.commit()

    assert closed == 1
    db_session.refresh(job_a)
    db_session.refresh(job_b)
    assert job_a.is_closed is False
    assert job_b.is_closed is True
    assert job_b.closed_at is not None


def test_strict_location_and_freshness_matching():
    # 1. Bengaluru onsite must NOT match Mumbai-only preference
    job_blr = Job(
        canonical_hash="blr1",
        company_name="BlrCorp",
        title="Software Engineer Intern",
        employment_type="internship",
        location_text="Bengaluru, India",
        remote_scope="unknown",
        work_arrangement="onsite",
        stipend_min=10000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="Python developer in Bangalore office.",
    )
    status, exclusions, unknowns = matching_service.evaluate_eligibility(
        job=job_blr,
        min_stipend_inr=7000,
        allowed_locations=["mumbai_onsite", "mumbai_hybrid"],
    )
    assert status == EligibilityStatus.EXCLUDED
    assert any("does not match candidate's selected city/remote preferences" in e for e in exclusions)

    # 2. Remote USA must NOT match Remote India
    job_us_remote = Job(
        canonical_hash="us1",
        company_name="USCorp",
        title="Backend Intern",
        employment_type="internship",
        location_text="Remote - US Only",
        remote_scope="us_only",
        stipend_min=15000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="US work authorization required.",
    )
    status_us, exclusions_us, _ = matching_service.evaluate_eligibility(
        job=job_us_remote,
        min_stipend_inr=7000,
        allowed_locations=["remote_india"],
    )
    assert status_us == EligibilityStatus.EXCLUDED

    # 3. APAC eligibility does not automatically imply India eligibility -> Needs Review
    job_apac = Job(
        canonical_hash="apac1",
        company_name="ApacCorp",
        title="Data Science Intern",
        employment_type="internship",
        location_text="Remote (APAC)",
        remote_scope="unknown",
        stipend_min=12000,
        stipend_currency="INR",
        stipend_period="monthly",
        description_text="APAC remote position.",
    )
    status_apac, _, unknowns_apac = matching_service.evaluate_eligibility(
        job=job_apac,
        min_stipend_inr=7000,
        allowed_locations=["remote_india"],
    )
    assert status_apac == EligibilityStatus.REVIEW
    assert any("APAC" in u for u in unknowns_apac)

    # 4. Freshness expiration: posting age > max allowed freshness
    old_date = datetime.now(UTC) - timedelta(days=45)
    job_old = Job(
        canonical_hash="old1",
        company_name="OldCorp",
        title="AI Engineer Intern",
        employment_type="internship",
        location_text="Mumbai, India",
        remote_scope="mumbai_onsite",
        stipend_min=20000,
        stipend_currency="INR",
        stipend_period="monthly",
        posted_at=old_date,
        description_text="Build AI models.",
    )
    status_old, exclusions_old, _ = matching_service.evaluate_eligibility(
        job=job_old,
        min_stipend_inr=7000,
        allowed_locations=["mumbai_onsite"],
        posting_freshness_days=30,
    )
    assert status_old == EligibilityStatus.EXCLUDED
    assert any("exceeds maximum freshness" in e for e in exclusions_old)
