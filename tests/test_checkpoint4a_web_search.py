"""Isolated regression tests for Checkpoint 4A: Tavily web_search_service."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base
from app.models.foundation import SystemSetting
from app.services import discovery_service, web_search_service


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


def test_positive_posting_url_and_domain_validation():
    assert web_search_service.is_valid_posting_url(
        "naukri", "https://www.naukri.com/job-listings-software-engineer-intern-12345"
    ) is True
    assert web_search_service.is_valid_posting_url(
        "naukri", "https://www.naukri.com/software-engineer-intern-jobs"
    ) is False
    assert web_search_service.is_valid_posting_url(
        "internshala", "https://internshala.com/internships/python-internship"
    ) is False
    assert web_search_service.is_valid_posting_url(
        "internshala", "https://internshala.com/internship/detail/python-intern-123"
    ) is True
    assert web_search_service.is_valid_posting_url(
        "unstop", "https://unstop.com/internships/ai-intern-1714353"
    ) is True
    assert web_search_service.is_valid_posting_url(
        "unstop", "https://evil.com/internships/ai-intern-1714353"
    ) is False


def test_strict_verification_statuses(monkeypatch: pytest.MonkeyPatch):
    class _MockResp:
        def __init__(self, status_code: int, text: str):
            self.status_code = status_code
            self.text = text

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url, **kwargs):
            if "empty200" in url:
                return _MockResp(200, "<html><body>Welcome</body></html>")
            if "closed" in url:
                return _MockResp(200, "<html><body>This job has expired.</body></html>")
            if "captcha" in url:
                return _MockResp(200, "<html><body>Cloudflare verify you are human</body></html>")
            if "generic" in url:
                return _MockResp(200, "<html><body>Job Description: Internship. Responsibilities & Skills. Apply now.</body></html>")
            return _MockResp(200, "<html><body>Posted on 2026-12-01. Stipend: INR 15000/month. Application deadline: 2026-12-20.</body></html>")

    monkeypatch.setattr("httpx.Client", _MockClient)
    assert web_search_service.verify_posting_url_strict("https://example.com/empty200") == "needs_verification"
    assert web_search_service.verify_posting_url_strict("https://example.com/closed") == "expired_closed"
    assert web_search_service.verify_posting_url_strict("https://example.com/captcha") == "needs_verification"
    assert web_search_service.verify_posting_url_strict("https://example.com/generic") == "needs_verification"
    assert web_search_service.verify_posting_url_strict("https://example.com/open") == "verified_open"


def test_credit_budget_enforcement(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-key")
    from app.core.config import get_settings
    get_settings.cache_clear()

    key = web_search_service._monthly_credit_key()
    db_session.add(SystemSetting(key=key, value_text="600"))
    db_session.commit()

    res = web_search_service.search_platform_vacancies(db_session, "naukri", ["Python"], ["Mumbai"])
    assert res["status"] == "blocked"
    assert "600" in str(res["error"])


def test_web_search_extraction_and_deduplication(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-key")
    from app.core.config import get_settings
    get_settings.cache_clear()

    class _MockResp:
        def __init__(self, status_code: int, payload: dict | None = None, text: str = ""):
            self.status_code = status_code
            self._payload = payload or {}
            self.text = text

        def json(self):
            return self._payload

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, json=None, **kwargs):
            return _MockResp(200, {
                "results": [
                    {
                        "url": "https://www.naukri.com/job-listings-python-intern-acme-mumbai-999",
                        "title": "Python Developer Intern - Acme Labs",
                        "content": "Internship in Mumbai. Stipend ₹15,000/month. Skills: Python, FastAPI.",
                    }
                ]
            })

        def get(self, url, **kwargs):
            return _MockResp(200, text="Job Description: Internship Responsibilities Skills Apply")

    monkeypatch.setattr("httpx.Client", _MockClient)
    res = web_search_service.search_platform_vacancies(db_session, "naukri", ["Python"], ["Mumbai"], max_queries=1)
    assert res["status"] == "completed"
    assert res["credits_consumed"] == 1
    vacs = res["vacancies"]
    assert isinstance(vacs, list) and len(vacs) == 1
    rec = discovery_service.convert_parsed_vacancy_to_normalized_record(vacs[0]["vacancy"])
    assert rec is not None
    j1, new1 = discovery_service.ingest_normalized_job(db_session, rec, source_platform="naukri", retrieval_method="web_search")
    j2, new2 = discovery_service.ingest_normalized_job(db_session, rec, source_platform="naukri", retrieval_method="web_search")
    assert new1 is True
    assert new2 is False
    assert j1.id == j2.id
    assert j1.retrieval_method == "web_search"


def test_reserve_search_credits_idempotent_with_request_id(db_session: Session):
    from app.services.web_search_service import reserve_search_credits, get_search_budget

    before = get_search_budget(db_session)["credits_used"]
    assert reserve_search_credits(db_session, 1, request_id="stable-req-001") is True
    assert reserve_search_credits(db_session, 1, request_id="stable-req-001") is True
    after = get_search_budget(db_session)["credits_used"]
    assert after == before + 1


def test_search_platform_vacancies_replay_skips_provider_call(db_session: Session, monkeypatch):
    from app.services import web_search_service

    calls = 0

    class _MockResp:
        status_code = 200
        def json(self):
            return {"results": []}

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def post(self, *args, **kwargs):
            nonlocal calls
            calls += 1
            return _MockResp()

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(web_search_service.get_settings(), "tavily_api_key", "test-key")
    before = web_search_service.get_search_budget(db_session)["credits_used"]
    web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="replay-task-1")
    web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="replay-task-1")
    after = web_search_service.get_search_budget(db_session)["credits_used"]
    assert calls == 1
    assert after == before + 1
