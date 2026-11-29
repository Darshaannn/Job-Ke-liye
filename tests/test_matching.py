from datetime import UTC, datetime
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
from app.models.matching import Job
from app.services.matching_service import DIMENSION_WEIGHTS, extract_skills, score_job_for_profile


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


def _auth(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/v1/auth/session")
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def test_weights_sum_to_100():
    assert sum(DIMENSION_WEIGHTS.values()) == 100.0


def test_skill_alias_no_java_javascript_collision():
    assert extract_skills("Looking for JavaScript and React") == {"javascript", "react"}
    assert extract_skills("Looking for Java and Spring") == {"java"}


def test_eligibility_gates_and_api_flow(client: TestClient, db_session: Session):
    headers = _auth(client)

    # Add Python skill fact
    client.post(
        "/api/v1/facts",
        headers=headers,
        json={
            "category": "skill",
            "fact_key": "python",
            "value": "Python, FastAPI, PostgreSQL",
            "source": "user",
            "status": "verified",
        },
    )

    jobs = [
        Job(
            canonical_hash="h1",
            company_name="Acme",
            title="Python Backend Intern",
            employment_type="internship",
            location_text="Mumbai",
            remote_scope="mumbai_hybrid",
            stipend_min=15000,
            stipend_currency="INR",
            stipend_period="monthly",
            description_text="Build FastAPI and PostgreSQL services in Python.",
            posted_at=datetime.now(UTC),
        ),
        Job(
            canonical_hash="h2",
            company_name="UnknownPayCo",
            title="GenAI Intern",
            employment_type="internship",
            location_text="Remote India",
            remote_scope="remote_india",
            stipend_min=None,
            stipend_currency=None,
            stipend_period="unknown",
            description_text="Work on LLM pipelines.",
        ),
        Job(
            canonical_hash="h3",
            company_name="USOnlyCo",
            title="ML Intern",
            employment_type="internship",
            location_text="San Francisco",
            remote_scope="us_only",
            stipend_min=2000,
            stipend_currency="USD",
            stipend_period="monthly",
            description_text="US work authorization required.",
        ),
        Job(
            canonical_hash="h4",
            company_name="LowPayCo",
            title="SDE Intern",
            employment_type="internship",
            location_text="Mumbai",
            remote_scope="mumbai_onsite",
            stipend_min=60000,
            stipend_currency="INR",
            stipend_period="yearly",
            description_text="5000 INR/month normalized.",
        ),
    ]
    db_session.add_all(jobs)
    db_session.commit()

    r1 = client.post(f"/api/v1/jobs/{jobs[0].id}/match", headers=headers)
    assert r1.status_code == 200
    assert r1.json()["eligibility_status"] == "eligible"
    assert 0.0 <= r1.json()["fit_score"] <= 100.0

    # Repeatability check
    r1_repeat = client.post(f"/api/v1/jobs/{jobs[0].id}/match", headers=headers)
    assert r1_repeat.json()["fit_score"] == r1.json()["fit_score"]

    # Unknown stipend -> review (never silently eligible)
    r2 = client.post(f"/api/v1/jobs/{jobs[1].id}/match", headers=headers)
    assert r2.json()["eligibility_status"] == "review"

    # US-only -> excluded
    r3 = client.post(f"/api/v1/jobs/{jobs[2].id}/match", headers=headers)
    assert r3.json()["eligibility_status"] == "excluded"
    assert r3.json()["fit_score"] == 0.0

    # Annual 60,000 INR -> 5,000/mo < 7,000 -> excluded
    r4 = client.post(f"/api/v1/jobs/{jobs[3].id}/match", headers=headers)
    assert r4.json()["eligibility_status"] == "excluded"

    # Filtered list
    eligible_list = client.get("/api/v1/matches?eligibility=eligible", headers=headers)
    assert eligible_list.status_code == 200
    res_data = eligible_list.json()
    items = res_data.get("items", res_data) if isinstance(res_data, dict) else res_data
    assert len(items) == 1


def test_synthetic_20_corpus_ranking(db_session: Session, fake_enc: EncryptionService):
    """Evaluate baseline ranker on 20 varied synthetic jobs (positives, unknowns, hard negatives)."""
    corpus = []
    for i in range(20):
        is_neg = i >= 14
        is_unk = 10 <= i < 14
        corpus.append(
            Job(
                canonical_hash=f"corpus-{i}",
                company_name=f"Corp{i}",
                title="Python FastAPI Intern" if i < 10 else "Other Role",
                employment_type="full_time" if is_neg else "internship",
                location_text="Mumbai" if not is_unk else "Unknown",
                remote_scope="mumbai_hybrid" if not is_unk else "unknown",
                stipend_min=None if is_unk else (5000 if is_neg else 15000),
                stipend_currency=None if is_unk else "INR",
                stipend_period="unknown" if is_unk else "monthly",
                description_text="Python FastAPI PostgreSQL" if i < 10 else "General office work",
            )
        )
    db_session.add_all(corpus)
    db_session.commit()

    results = [score_job_for_profile(db_session, fake_enc, j) for j in corpus]
    eligible = [r for r in results if r.eligibility_status.value == "eligible"]
    review = [r for r in results if r.eligibility_status.value == "review"]
    excluded = [r for r in results if r.eligibility_status.value == "excluded"]

    assert len(eligible) == 10
    assert len(review) == 4
    assert len(excluded) == 6
