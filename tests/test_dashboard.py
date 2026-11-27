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
from app.models.events import PersistedEvent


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

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_encryption_service] = lambda: EncryptionService(
        FakeKeyring(), auto_provision=True
    )
    with TestClient(app) as c:
        yield c


def test_dashboard_summary_and_sse_replay(client: TestClient, db_session: Session):
    resp = client.post("/api/v1/auth/session")
    assert resp.status_code == 200

    db_session.add_all(
        [
            PersistedEvent(event_type="SYSTEM_READY", summary="Worker initialized"),
            PersistedEvent(event_type="MATCH_UPDATED", summary="Scored 1 job"),
        ]
    )
    db_session.commit()

    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    assert summary.json()["latest_event_id"] == 2
    assert summary.json()["controls"]["dry_run"] is True

    # SSE replay from Last-Event-ID: 1 -> should only return event id 2
    sse = client.get("/api/v1/events", headers={"Last-Event-ID": "1"})
    assert sse.status_code == 200
    assert "id: 2" in sse.text
    assert "id: 1" not in sse.text
