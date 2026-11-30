import io
from docx import Document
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


def test_docx_resume_parse_and_answer_bank(client: TestClient):
    resp = client.post("/api/v1/auth/session")
    headers = {"X-CSRF-Token": resp.json()["csrf_token"]}

    # Create synthetic DOCX in memory
    doc = Document()
    doc.add_paragraph("Synthetic Student | synth@example.invalid | 9876543210")
    doc.add_paragraph("https://github.com/synthstudent https://linkedin.com/in/synthstudent")
    doc.add_paragraph("Skills: Python, FastAPI, PostgreSQL, React")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    upload = client.post(
        "/api/v1/resume/parse",
        headers=headers,
        files={"file": ("resume.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert upload.status_code == 200
    data = upload.json()
    assert data["email"] == "synth@example.invalid"
    assert any("python" == s.lower() for s in data["skills"])
    assert data["github_url"] == "https://github.com/synthstudent"

    # Reject non-PDF/DOCX
    bad = client.post(
        "/api/v1/resume/parse",
        headers=headers,
        files={"file": ("evil.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad.status_code == 400

    # Answer bank CRUD
    ans = client.post(
        "/api/v1/answer-bank",
        headers=headers,
        json={"category": "availability", "question_pattern": "When can you join?", "answer_text": "Immediately"},
    )
    assert ans.status_code == 201
    ab_id = ans.json()["id"]

    listed = client.get("/api/v1/answer-bank", headers=headers)
    assert len(listed.json()) == 1

    # Update answer bank entry
    upd = client.put(
        f"/api/v1/answer-bank/{ab_id}",
        headers=headers,
        json={"answer_text": "Immediately or within 15 days"},
    )
    assert upd.status_code == 200
    assert upd.json()["answer_text"] == "Immediately or within 15 days"

    # Delete answer bank entry
    del_res = client.delete(f"/api/v1/answer-bank/{ab_id}", headers=headers)
    assert del_res.status_code == 204

    # Resume version management
    pdf_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    upload_v = client.post(
        "/api/v1/resume/versions",
        headers=headers,
        files={"file": ("my_resume.pdf", pdf_content, "application/pdf")},
        data={"label": "Primary Resume"},
    )
    assert upload_v.status_code == 201
    v_id = upload_v.json()["id"]
    assert upload_v.json()["is_active"] is True

    # List versions
    v_list = client.get("/api/v1/resume/versions", headers=headers)
    assert v_list.status_code == 200
    assert len(v_list.json()) == 1

    # Download version
    dl = client.get(f"/api/v1/resume/versions/{v_id}/download", headers=headers)
    assert dl.status_code == 200
    assert dl.content == pdf_content

    # Delete version
    del_v = client.delete(f"/api/v1/resume/versions/{v_id}", headers=headers)
    assert del_v.status_code == 204

    # AI settings endpoint tests
    ai_get = client.get("/api/v1/ai/settings", headers=headers)
    assert ai_get.status_code == 200
    assert "cloud_ai_consent" in ai_get.json()

    ai_put = client.put(
        "/api/v1/ai/settings",
        headers=headers,
        json={"cloud_ai_consent": True, "selected_model": "openai/gpt-oss-120b"},
    )
    assert ai_put.status_code == 200

    # Gmail status endpoint test
    gm_stat = client.get("/api/v1/oauth/gmail/status", headers=headers)
    assert gm_stat.status_code == 200
    assert "connected" in gm_stat.json()
