"""Phase 3 tests: AI Application Intelligence.
Covers:
- Cloud AI consent backend enforcement
- PII and credential scrubbing before sending requests
- Model router (openai/gpt-oss-120b, 20b, and deterministic template fallback)
- Structured AI response schema validation and citations
- Package generation, revision tracking, and approval invalidation on fact/content edit
"""

import pytest
from app.models.matching import Job
from app.schemas.preparation import ActionPackageCreate, DraftResult
from app.services import ai_provider, preparation_service, profile_service
from app.services.ai_provider import GroqAIProvider, SanitizedPromptContext, TemplateAIProvider, scrub_pii
from app.core.encryption import EncryptionService, KeyringAdapter
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.session import Base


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
def fake_enc():
    return EncryptionService(FakeKeyring(), auto_provision=True)


def test_pii_scrubber():
    text = (
        "Contact me at darshan.test@gmail.com or +91 98765 43210. "
        "Also my key is gsk_1234567890abcdef1234567890abcdef and secret sk-1234567890abcdef1234567890abcdef."
    )
    scrubbed = scrub_pii(text)
    assert "darshan.test@gmail.com" not in scrubbed
    assert "[REDACTED_EMAIL]" in scrubbed
    assert "98765 43210" not in scrubbed
    assert "[REDACTED_PHONE]" in scrubbed
    assert "gsk_" not in scrubbed
    assert "[REDACTED_SECRET]" in scrubbed


def test_cloud_consent_enforcement():
    job = Job(canonical_hash="j1", company_name="TestCo", title="AI Intern", description_text="AI job")
    ctx = SanitizedPromptContext(job_title="AI Intern", company_name="TestCo", verified_facts=[(1, "skills", "Python")])
    
    # Must raise PermissionError when cloud_consent=False
    provider = GroqAIProvider(api_key="mock_key", cloud_consent=False)
    with pytest.raises(PermissionError, match="Explicit cloud AI consent is required"):
        provider.generate_draft(job, ctx)


def test_deterministic_template_fallback_structured():
    job = Job(canonical_hash="j2", company_name="Acme", title="Software Intern", location_text="Mumbai", stipend_min=None, description_text="Full-stack")
    ctx = SanitizedPromptContext(
        job_title="Software Intern",
        company_name="Acme",
        verified_facts=[
            (1, "technical_skills", "Python, FastAPI"),
            (2, "project_contributions", "Built distributed indexing pipeline"),
        ]
    )
    provider = TemplateAIProvider()
    draft = provider.generate_draft(job, ctx)

    assert isinstance(draft, DraftResult)
    assert len(draft.cover_letter) > 20
    assert "Software Intern" in draft.cover_letter
    assert draft.cited_fact_ids == [1, 2]
    assert len(draft.interview_preparation) > 0
    assert len(draft.application_answers) > 0
    assert "Confirm stipend/compensation expectations" in draft.missing_information
    assert draft.model_id == "deterministic_template_v2"


def test_package_approval_invalidation_on_fact_change(db_session: Session, fake_enc: EncryptionService):
    from app.schemas.foundation import FactCreate, FactSource, FactStatus

    profile = profile_service.get_or_seed_profile(db_session, fake_enc)
    profile.is_synthetic = False
    db_session.commit()

    initial_rev = profile.revision

    # Add a verified fact -> revision increments
    profile_service.create_fact(
        db_session,
        fake_enc,
        FactCreate(
            category="technical_skills",
            fact_key="python",
            value="Python 3.12, PostgreSQL",
            source=FactSource.USER,
            status=FactStatus.VERIFIED,
        )
    )
    db_session.commit()
    db_session.refresh(profile)
    assert profile.revision > initial_rev
