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


def test_cp02_freshness_days_and_skip_known_closed_before_fetch(db_session: Session, monkeypatch):
    from app.models.discovery import JobOccurrence
    from app.models.matching import Job
    from app.services import web_search_service

    closed_url = "https://internshala.com/internship/detail/closed-python-intern-123"
    open_url = "https://internshala.com/internship/detail/open-python-intern-456"

    job = Job(
        canonical_hash="cp02-closed-1",
        company_name="ClosedCo",
        title="Python Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_hybrid",
        description_text="Python",
        is_closed=True,
    )
    db_session.add(job)
    db_session.flush()
    db_session.add(JobOccurrence(job_id=job.id, source_id=1, external_job_id="cp02-c1", apply_url=closed_url))
    db_session.commit()

    seen_payloads = []
    fetched_urls = []

    class _MockResp:
        status_code = 200
        def json(self):
            return {
                "results": [
                    {"url": closed_url, "title": "Python Intern - ClosedCo", "content": "Stipend 10000"},
                    {"url": open_url, "title": "Python Intern - OpenCo", "content": "Stipend 15000"},
                ]
            }

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def post(self, url, json=None, **kwargs):
            seen_payloads.append(json)
            return _MockResp()

    def _mock_verify(u: str) -> str:
        fetched_urls.append(u)
        return "verified_open"

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(web_search_service, "verify_posting_url_strict", _mock_verify)
    monkeypatch.setattr(web_search_service.get_settings(), "tavily_api_key", "test-key")

    res = web_search_service.search_platform_vacancies(
        db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, days=14
    )
    assert seen_payloads[0]["days"] == 14
    assert closed_url not in fetched_urls
    assert open_url in fetched_urls
    assert len(res["vacancies"]) == 1


def test_cp02_two_cycle_freshness_ordering_and_cost_control(db_session: Session, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from app.models.discovery import JobOccurrence
    from app.models.matching import Job
    from app.services import web_search_service

    now = datetime.now(UTC)
    url_a = "https://internshala.com/internship/detail/sde-intern?job_id=101"
    url_b = "https://internshala.com/internship/detail/sde-intern?job_id=102"
    url_c = "https://internshala.com/internship/detail/sde-intern?job_id=103"
    url_closed = "https://internshala.com/internship/detail/closed-intern"

    # Seed known closed listing with tracking param
    closed_job = Job(
        canonical_hash="cp02-2c-closed",
        company_name="ClosedCo",
        title="Closed Intern",
        employment_type="internship",
        location_text="Mumbai",
        remote_scope="mumbai_hybrid",
        description_text="Python",
        is_closed=True,
    )
    db_session.add(closed_job)
    db_session.flush()
    db_session.add(JobOccurrence(job_id=closed_job.id, source_id=1, external_job_id="c-1", apply_url=url_closed))
    db_session.commit()

    posted_dates = {
        url_a: (now - timedelta(days=2)).isoformat(),
        url_b: (now - timedelta(days=1)).isoformat(),
        url_c: now.isoformat(),
    }
    cycle = {"n": 1, "search_calls": 0, "fetches": []}

    class _MockResp:
        status_code = 200
        def json(self):
            base = [
                {"url": url_a + ("&utm_source=feed" if cycle["n"] == 2 else ""), "title": "SDE Intern A - Alpha", "content": "Stipend 10000", "published_date": posted_dates[url_a]},
                {"url": url_b + ("&utm_source=feed" if cycle["n"] == 2 else ""), "title": "SDE Intern B - Beta", "content": "Stipend 15000", "published_date": posted_dates[url_b]},
                {"url": url_closed + ("?utm_source=feed" if cycle["n"] == 2 else ""), "title": "Closed Intern - ClosedCo", "content": "Stipend 10000"},
            ]
            if cycle["n"] == 2:
                base.append({"url": url_c, "title": "SDE Intern C - Gamma", "content": "Stipend 20000", "published_date": posted_dates[url_c]})
            return {"results": base}

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def post(self, *args, **kwargs):
            cycle["search_calls"] += 1
            return _MockResp()

    def _mock_verify(u: str) -> str:
        cycle["fetches"].append(u)
        return "verified_open"

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(web_search_service, "verify_posting_url_strict", _mock_verify)
    monkeypatch.setattr(web_search_service.get_settings(), "tavily_api_key", "test-key")

    r1 = web_search_service.search_platform_vacancies(
        db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="cp02-day1", days=7
    )
    assert [v["vacancy"].title for v in r1["vacancies"]] == ["SDE Intern B", "SDE Intern A"]
    assert all(url_closed not in f for f in cycle["fetches"])

    cycle["n"] = 2
    r2 = web_search_service.search_platform_vacancies(
        db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="cp02-day2", days=7
    )
    assert [v["vacancy"].title for v in r2["vacancies"]] == ["SDE Intern C", "SDE Intern B", "SDE Intern A"]
    assert cycle["search_calls"] == 2


def test_cp02_clock_controlled_verification_window(db_session: Session, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from app.models.discovery import JobOccurrence
    from app.models.matching import Job
    from app.services import web_search_service

    t0 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
    clock = {"now": t0}

    class _FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"]

    url_a = "https://internshala.com/internship/detail/sde-intern?job_id=201"
    url_b = "https://internshala.com/internship/detail/sde-intern?job_id=202"
    url_c = "https://internshala.com/internship/detail/sde-intern?job_id=203"

    # Seed A, B, C as open/unseen
    state = {"phase": 0, "fetches": []}

    class _MockResp:
        status_code = 200
        def json(self):
            res = [
                {"url": url_a + ("&utm_source=feed" if state["phase"] >= 1 else ""), "title": "Intern A - Alpha", "content": "Stipend 10000", "published_date": (t0 - timedelta(days=2)).isoformat()},
                {"url": url_b + ("&utm_source=feed" if state["phase"] >= 1 else ""), "title": "Intern B - Beta", "content": "Stipend 15000", "published_date": (t0 - timedelta(days=1)).isoformat()},
            ]
            if state["phase"] >= 1:
                res.append({"url": url_c, "title": "Intern C - Gamma", "content": "Stipend 20000", "published_date": (t0 + timedelta(hours=12)).isoformat()})
            return {"results": res}

    class _MockClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw): return _MockResp()

    def _mock_verify(u: str) -> str:
        state["fetches"].append(u)
        if state["phase"] == 2 and "job_id=202" in u:
            return "expired_closed"
        return "verified_open"

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(web_search_service, "verify_posting_url_strict", _mock_verify)
    monkeypatch.setattr(web_search_service, "datetime", _FakeDT)
    from app.services import discovery_service
    monkeypatch.setattr(discovery_service, "datetime", _FakeDT)
    monkeypatch.setattr(web_search_service.get_settings(), "tavily_api_key", "test-key")

    # T+0h: A and B fetched
    r0 = web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="clk-0")
    assert [v["vacancy"].title for v in r0["vacancies"]] == ["Intern B", "Intern A"]
    assert len(state["fetches"]) == 2

    # Persist A and B with last_verified_at = t0
    for idx, (u, title) in enumerate([(url_a, "Intern A"), (url_b, "Intern B")]):
        j = Job(canonical_hash=f"clk-{idx}", company_name="Co", title=title, employment_type="internship", location_text="Mumbai", remote_scope="mumbai_hybrid", description_text="Py", verification_status="verified_open", last_verified_at=t0)
        db_session.add(j); db_session.flush()
        db_session.add(JobOccurrence(job_id=j.id, source_id=1, external_job_id=f"clk-e-{idx}", apply_url=u))
    db_session.commit()

    # T+12h: only C fetched
    state["phase"] = 1
    state["fetches"].clear()
    clock["now"] = t0 + timedelta(hours=12)
    r1 = web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="clk-12")
    assert [v["vacancy"].title for v in r1["vacancies"]] == ["Intern C", "Intern B", "Intern A"]
    assert state["fetches"] == [url_c]

    jc = Job(canonical_hash="clk-2", company_name="Co", title="Intern C", employment_type="internship", location_text="Mumbai", remote_scope="mumbai_hybrid", description_text="Py", verification_status="verified_open", last_verified_at=clock["now"])
    db_session.add(jc); db_session.flush()
    db_session.add(JobOccurrence(job_id=jc.id, source_id=1, external_job_id="clk-e-2", apply_url=url_c))
    db_session.commit()

    # T+25h: A and B rechecked (B closed), C reused
    state["phase"] = 2
    state["fetches"].clear()
    clock["now"] = t0 + timedelta(hours=25)
    r2 = web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="clk-25")
    assert [v["vacancy"].title for v in r2["vacancies"]] == ["Intern C", "Intern A"]
    assert len(state["fetches"]) == 2
    jb = db_session.query(Job).filter(Job.canonical_hash == "clk-1").one()
    assert jb.is_closed is True
    assert jb.verification_status == "expired_closed"


def test_cp02_scheduler_discovery_to_matches(db_session: Session, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from app.models.discovery import Task
    from app.models.matching import Job
    from app.services import platform_service, scheduler, web_search_service
    platform_service.ensure_platforms_seeded(db_session)

    t0 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
    clock = {"now": t0}

    class _FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"]

    url_a = "https://internshala.com/internship/detail/sde-intern?job_id=301"
    url_b = "https://internshala.com/internship/detail/sde-intern?job_id=302"
    url_c = "https://internshala.com/internship/detail/sde-intern?job_id=303"
    state = {"phase": 0, "fetches": [], "search_calls": 0}

    class _MockResp:
        status_code = 200
        def json(self):
            res = [
                {"url": url_a + ("&utm_source=feed" if state["phase"] >= 1 else ""), "title": "Intern A - Alpha", "content": "Stipend 10000", "published_date": (t0 - timedelta(days=2)).isoformat()},
                {"url": url_b + ("&utm_source=feed" if state["phase"] >= 1 else ""), "title": "Intern B - Beta", "content": "Stipend 15000", "published_date": (t0 - timedelta(days=1)).isoformat()},
            ]
            if state["phase"] >= 1:
                res.append({"url": url_c, "title": "Intern C - Gamma", "content": "Stipend 20000", "published_date": (t0 + timedelta(hours=12)).isoformat()})
            return {"results": res}

    class _MockClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw):
            state["search_calls"] += 1
            return _MockResp()

    def _mock_verify(u: str) -> str:
        state["fetches"].append(u)
        if state["phase"] == 2 and "302" in u:
            return "expired_closed"
        return "verified_open"

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(web_search_service, "verify_posting_url_strict", _mock_verify)
    monkeypatch.setattr(web_search_service, "datetime", _FakeDT)
    from app.services import discovery_service
    monkeypatch.setattr(discovery_service, "datetime", _FakeDT)
    monkeypatch.setattr(web_search_service.get_settings(), "tavily_api_key", "test-key")

    # T+0h
    r0 = web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="sched-0")
    assert [v["vacancy"].title for v in r0["vacancies"]] == ["Intern B", "Intern A"]
    assert len(state["fetches"]) == 2
    for v in r0["vacancies"]:
        j = Job(canonical_hash=v["vacancy"].application_url, company_name=v["vacancy"].employer_name, title=v["vacancy"].title, employment_type="internship", location_text="Mumbai", remote_scope="mumbai_hybrid", description_text="Py", verification_status="verified_open", last_verified_at=t0, posted_at=datetime.fromisoformat(v["posted_at"]))
        db_session.add(j); db_session.flush()
        from app.models.discovery import JobOccurrence
        db_session.add(JobOccurrence(job_id=j.id, source_id=1, external_job_id=v["vacancy"].application_url, apply_url=v["vacancy"].application_url))
    db_session.commit()

    # T+12h
    state["phase"] = 1
    state["fetches"].clear()
    clock["now"] = t0 + timedelta(hours=12)
    r1 = web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="sched-12")
    assert [v["vacancy"].title for v in r1["vacancies"]] == ["Intern C", "Intern B", "Intern A"]
    assert len(state["fetches"]) == 1
    vc = r1["vacancies"][0]
    jc = Job(canonical_hash=vc["vacancy"].application_url, company_name=vc["vacancy"].employer_name, title=vc["vacancy"].title, employment_type="internship", location_text="Mumbai", remote_scope="mumbai_hybrid", description_text="Py", verification_status="verified_open", last_verified_at=clock["now"], posted_at=datetime.fromisoformat(vc["posted_at"]))
    db_session.add(jc); db_session.flush()
    db_session.add(JobOccurrence(job_id=jc.id, source_id=1, external_job_id=vc["vacancy"].application_url, apply_url=vc["vacancy"].application_url))
    db_session.commit()

    # T+25h
    state["phase"] = 2
    state["fetches"].clear()
    clock["now"] = t0 + timedelta(hours=25)
    r2 = web_search_service.search_platform_vacancies(db_session, "internshala", ["Python"], ["Mumbai"], max_queries=1, request_id="sched-25")
    assert [v["vacancy"].title for v in r2["vacancies"]] == ["Intern C", "Intern A"]
    assert len(state["fetches"]) == 2
    assert state["search_calls"] == 3


def test_cp02_real_scheduler_to_matches_api(db_session: Session, monkeypatch):
    import json
    from datetime import UTC, datetime, timedelta
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker
    from app.db.session import get_db
    from app.main import app
    from app.models.discovery import Task
    from app.models.foundation import Profile, SystemSetting
    from app.services import platform_service, scheduler, web_search_service
    platform_service.ensure_platforms_seeded(db_session)

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    t0 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
    clock = {"now": t0}

    class _FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"]

    # Point scheduler.get_session_factory at the same isolated engine as db_session
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=db_session.get_bind())
    monkeypatch.setattr(scheduler, "get_session_factory", lambda: TestSession)
    monkeypatch.setattr(web_search_service, "datetime", _FakeDT)
    from app.services import discovery_service
    monkeypatch.setattr(discovery_service, "datetime", _FakeDT)
    monkeypatch.setattr(web_search_service.get_settings(), "tavily_api_key", "test-key")

    db_session.add(SystemSetting(key="discovery_enabled", value_bool=True))
    db_session.commit()
    headers = {"X-CSRF-Token": client.post("/api/v1/auth/session").json()["csrf_token"]}
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"display_name": "Test Candidate", "contact": {"email": "t@example.com", "phone": "9876543210", "city": "Mumbai"}, "is_synthetic": False},
    )

    url_a = "https://internshala.com/internship/detail/sde-intern-401"
    url_b = "https://internshala.com/internship/detail/sde-intern-402"
    url_c = "https://internshala.com/internship/detail/sde-intern-403"
    state = {"phase": 0, "fetches": [], "search_calls": 0}

    class _MockResp:
        status_code = 200
        def json(self):
            res = [
                {"url": url_a + ("?utm_source=feed" if state["phase"] >= 1 else ""), "title": "Intern A - Alpha", "content": "Stipend 10000", "published_date": (t0 - timedelta(days=2)).isoformat()},
                {"url": url_b + ("?utm_source=feed" if state["phase"] >= 1 else ""), "title": "Intern B - Beta", "content": "Stipend 15000", "published_date": (t0 - timedelta(days=1)).isoformat()},
            ]
            if state["phase"] >= 1:
                res.append({"url": url_c, "title": "Intern C - Gamma", "content": "Stipend 20000", "published_date": (t0 + timedelta(hours=12)).isoformat()})
            return {"results": res}

    class _MockClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw):
            state["search_calls"] += 1
            return _MockResp()

    def _mock_verify(u: str) -> str:
        state["fetches"].append(u)
        if state["phase"] == 2 and "402" in u:
            return "expired_closed"
        return "verified_open"

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(web_search_service, "verify_posting_url_strict", _mock_verify)

    # T+0h
    t1 = Task(task_type="platform_search", status="pending", payload_json=json.dumps({"platform_ids": ["internshala"], "retrieval_methods": ["web_search"], "lookback_days": 7}))
    db_session.add(t1); db_session.commit()
    res0 = scheduler.execute_platform_search_sync(t1.id)
    assert res0["status"] in {"completed", "ok", "partial"}, f"res0={res0}"
    m0 = client.get("/api/v1/matches?sort_by=posted_at&sort_dir=desc", headers=headers)
    assert m0.status_code == 200
    titles0 = [it["job_title"] for it in m0.json()["items"]]
    assert titles0 == ["Intern B", "Intern A"]

    # T+12h
    state["phase"] = 1
    state["fetches"].clear()
    clock["now"] = t0 + timedelta(hours=12)
    t2 = Task(task_type="platform_search", status="pending", payload_json=json.dumps({"platform_ids": ["internshala"], "retrieval_methods": ["web_search"], "lookback_days": 7}))
    db_session.add(t2); db_session.commit()
    res1 = scheduler.execute_platform_search_sync(t2.id)
    assert res1["status"] in {"completed", "ok", "partial"}
    m1 = client.get("/api/v1/matches?sort_by=posted_at&sort_dir=desc", headers=headers)
    assert m1.status_code == 200
    assert [it["job_title"] for it in m1.json()["items"]] == ["Intern C", "Intern B", "Intern A"]
    assert len(state["fetches"]) == 1

    # T+25h
    state["phase"] = 2
    state["fetches"].clear()
    clock["now"] = t0 + timedelta(hours=25)
    t3 = Task(task_type="platform_search", status="pending", payload_json=json.dumps({"platform_ids": ["internshala"], "retrieval_methods": ["web_search"], "lookback_days": 7}))
    db_session.add(t3); db_session.commit()
    res2 = scheduler.execute_platform_search_sync(t3.id)
    assert res2["status"] in {"completed", "ok", "partial"}
    m2 = client.get("/api/v1/matches?sort_by=posted_at&sort_dir=desc", headers=headers)
    assert m2.status_code == 200
    assert [it["job_title"] for it in m2.json()["items"]] == ["Intern C", "Intern A"]
    assert len(state["fetches"]) == 2
