import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import get_encryption_service
from app.core.encryption import EncryptionService, KeyringAdapter
from app.core.security import clear_local_sessions
from app.db.session import Base, get_db
from app.main import create_app
from app.models.matching import Job
from app.services.discovery_service import claim_next_task, enqueue_task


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


def test_manual_import_deduplication_and_task_lease(client: TestClient, db_session: Session):
    headers = _auth(client)

    j1 = client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "source_name": "linkedin",
            "external_job_id": "li-101",
            "company_name": "Acme",
            "title": "Python Intern",
            "location_text": "Mumbai",
            "remote_scope": "mumbai_hybrid",
            "stipend_min": 15000,
            "stipend_currency": "INR",
            "stipend_period": "monthly",
            "description_text": "FastAPI and PostgreSQL",
        },
    )
    assert j1.status_code == 201

    # Same company+title+location from another source -> deduplicated to same Job ID
    j2 = client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "source_name": "wellfound",
            "external_job_id": "wf-999",
            "company_name": "Acme",
            "title": "Python Intern",
            "location_text": "Mumbai",
            "description_text": "Duplicate posting",
        },
    )
    assert j2.status_code == 201
    assert j2.json()["id"] == j1.json()["id"]
    assert db_session.scalar(select(func.count(Job.id))) == 1

    # Durable task queue lease
    t = enqueue_task(db_session, "discovery_sync")
    claimed = claim_next_task(db_session, lease_seconds=60)
    assert claimed is not None
    assert claimed.id == t.id
    assert claimed.status == "running"


def test_discovery_scan_paused_and_mocked_greenhouse(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch
):
    from app.models.matching import Job
    from app.services import discovery_service

    headers = _auth(client)
    provider_called = False

    def _mock_fetch(board: str):
        nonlocal provider_called
        provider_called = True
        return [
            {
                "external_job_id": "gh-1",
                "title": "Python Intern",
                "location_text": "Mumbai",
                "apply_url": "https://boards.greenhouse.io/exampleboard/jobs/1",
                "description_text": "FastAPI",
            }
        ]

    monkeypatch.setattr(discovery_service, "fetch_greenhouse_board", _mock_fetch)
    before_jobs = db_session.query(Job).count()

    # 1. Discovery paused -> retired 410
    paused = client.post(
        "/api/v1/discovery/scan",
        headers=headers,
        json={"source": "greenhouse", "board_token": "exampleboard"},
    )
    assert paused.status_code == 410
    assert paused.json()["detail"]["code"] == "LEGACY_ATS_RETIRED"

    # 2. Discovery enabled -> still retired 410, no provider call, no imported job
    client.post("/api/v1/controls/discovery", headers=headers, json={"enabled": True})
    res = client.post(
        "/api/v1/discovery/scan",
        headers=headers,
        json={"source": "greenhouse", "board_token": "exampleboard"},
    )
    assert res.status_code == 410
    assert res.json()["detail"]["code"] == "LEGACY_ATS_RETIRED"
    assert provider_called is False
    assert db_session.query(Job).count() == before_jobs
