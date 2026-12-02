import pytest
from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.session import Base
from app.services.outreach_service import (
    is_safe_public_url,
    fetch_safe_page_content,
    research_company_evidence,
    create_outreach_draft,
)
from app.models.outreach import Company, Contact, OutreachDraft
from app.models.matching import Match
from app.schemas.outreach import OutreachDraftCreate, OutreachChannel, OutreachType
from app.models.foundation import Profile, ProfileFact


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



def test_is_safe_public_url():
    # Valid external URLs
    assert is_safe_public_url("https://example.com/careers") is True
    assert is_safe_public_url("https://google.com/about") is True
    assert is_safe_public_url("http://openai.com") is True

    # SSRF / Dangerous targets
    assert is_safe_public_url("http://127.0.0.1:8000/api") is False
    assert is_safe_public_url("http://localhost:3000") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data") is False
    assert is_safe_public_url("http://10.0.0.1/admin") is False
    assert is_safe_public_url("http://192.168.1.1") is False
    assert is_safe_public_url("file:///etc/passwd") is False
    assert is_safe_public_url("ftp://ftp.example.com") is False
    assert is_safe_public_url("") is False


def test_research_company_evidence_safe(db_session):
    company = Company(
        name="TestSafeCorp",
        official_domain="testsafe.com",
        careers_url="https://testsafe.com/careers",
        verification_status="unverified",
        evidence_summary="Initial verification pending",
    )
    db_session.add(company)
    db_session.commit()

    with patch("app.services.outreach_service.fetch_safe_page_content") as mock_fetch, patch(
        "app.core.config.get_settings"
    ) as mock_settings:
        mock_settings.return_value.tavily_api_key = ""
        mock_fetch.return_value = (
            "<html><body>"
            "<h1>About TestSafeCorp</h1>"
            "<p>We build high performance Python and React applications using AI and cloud infrastructure in Mumbai.</p>"
            "</body></html>"
        )
        updated = research_company_evidence(db_session, company.id)
        assert updated.verification_status == "verified"
        assert "testsafe.com" in updated.evidence_summary
        assert "TestSafeCorp" in (updated.description or "")
        assert updated.last_researched_at is not None


def test_outreach_draft_generation_linkedin_length(db_session):
    company = Company(
        name="Nexus Labs",
        official_domain="nexuslabs.ai",
        verification_status="verified",
        evidence_summary="Verified tech company.",
    )
    db_session.add(company)
    db_session.flush()

    contact = Contact(
        company_id=company.id,
        full_name="Priya Patel",
        role_title="Head of Engineering",
        linkedin_url="https://linkedin.com/in/priyapatel",
        is_verified_hiring_contact=True,
        opted_out=False,
    )
    db_session.add(contact)
    db_session.flush()

    # Candidate profile and skills
    from app.core.encryption import EncryptionService, OSKeyringAdapter
    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)

    profile = Profile(
        owner_id="local_user",
        display_name="Dev Candidate",
        encrypted_contact_json=enc.encrypt('{"email": "dev@example.com"}'),
        is_synthetic=False,
        revision=1,
    )
    db_session.add(profile)
    db_session.flush()

    fact = ProfileFact(
        profile_id=profile.id,
        category="skill",
        fact_key="skill_python",
        encrypted_value=enc.encrypt("Python, FastAPI, and React"),
        status="verified",
    )
    db_session.add(fact)
    db_session.commit()

    # Create LinkedIn manual draft
    draft = create_outreach_draft(
        db=db_session,
        payload=OutreachDraftCreate(
            company_id=company.id,
            contact_id=contact.id,
            channel=OutreachChannel.LINKEDIN_MANUAL,
            outreach_type=OutreachType.SPECULATIVE,
        ),
    )

    assert draft is not None
    assert draft.channel == "linkedin_manual"
    assert len(draft.body_text) <= 280, f"LinkedIn draft exceeded 280 chars: {len(draft.body_text)}"
    assert "Priya" in draft.body_text or "Nexus Labs" in draft.body_text


def test_outreach_post_application_fallback_when_not_in_tracker(db_session):
    company = Company(
        name="Alpha Dynamics",
        official_domain="alphadynamics.io",
        verification_status="verified",
        evidence_summary="Verified tech company.",
    )
    db_session.add(company)
    db_session.flush()

    contact = Contact(
        company_id=company.id,
        full_name="Rohan Verma",
        role_title="Technical Recruiter",
        is_verified_hiring_contact=True,
        opted_out=False,
    )
    db_session.add(contact)
    db_session.commit()

    # Candidate has NOT applied to Alpha Dynamics in Tracker
    # Requesting "post_application" should safely downgrade or format honestly as speculative inquiry
    draft = create_outreach_draft(
        db=db_session,
        payload=OutreachDraftCreate(
            company_id=company.id,
            contact_id=contact.id,
            channel=OutreachChannel.EMAIL_DRAFT,
            outreach_type=OutreachType.POST_APPLICATION,
        ),
    )

    assert draft is not None
    # Must not claim already applied since there is no Tracker submission record
    assert "following up on my application" not in draft.body_text.lower() or draft.outreach_type == "speculative"


def test_outreach_blocked_for_opted_out_or_unverified(db_session):
    company = Company(
        name="Beta Systems",
        official_domain="betasystems.com",
        verification_status="verified",
    )
    db_session.add(company)
    db_session.flush()

    opted_out_contact = Contact(
        company_id=company.id,
        full_name="Jane Doe",
        role_title="Talent Lead",
        is_verified_hiring_contact=True,
        opted_out=True,
    )
    unverified_contact = Contact(
        company_id=company.id,
        full_name="John Doe",
        role_title="Unknown",
        is_verified_hiring_contact=False,
        opted_out=False,
    )
    db_session.add_all([opted_out_contact, unverified_contact])
    db_session.commit()

    # Opted-out contact must raise PermissionError
    with pytest.raises(PermissionError):
        create_outreach_draft(
            db=db_session,
            payload=OutreachDraftCreate(
                company_id=company.id,
                contact_id=opted_out_contact.id,
                channel=OutreachChannel.EMAIL_DRAFT,
                outreach_type=OutreachType.SPECULATIVE,
            ),
        )

    # Unverified contact must raise PermissionError
    with pytest.raises(PermissionError):
        create_outreach_draft(
            db=db_session,
            payload=OutreachDraftCreate(
                company_id=company.id,
                contact_id=unverified_contact.id,
                channel=OutreachChannel.EMAIL_DRAFT,
                outreach_type=OutreachType.SPECULATIVE,
            ),
        )
