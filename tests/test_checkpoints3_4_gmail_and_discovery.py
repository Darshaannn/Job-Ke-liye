"""Isolated regression tests for Checkpoints 3 & 4: Gmail OAuth, scoped sync, MIME/HTML parsing, and mapping."""

import base64
from datetime import UTC, datetime, timedelta
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import get_encryption_service
from app.core.encryption import EncryptionService, KeyringAdapter
from app.db.session import Base, get_db
from app.main import app
from app.models.email import GmailSyncState, OAuthConnection, ProcessedGmailMessage
from app.services import discovery_service, email_service
from app.services.alert_parser import (
    ParsedVacancy,
    detect_sender_platform,
    extract_mime_content,
    is_promotional_email,
    parse_job_alert_email_multi,
)


class _FakeKeyring(KeyringAdapter):
    def __init__(self) -> None:
        self._key: str | None = "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE="

    def get_key(self, service: str, account: str) -> str | None:
        return self._key

    def set_key(self, service: str, account: str, value: str) -> None:
        self._key = value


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


@pytest.fixture()
def client(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.services.scheduler.start_scheduler", lambda: None)
    monkeypatch.setattr("app.services.scheduler.stop_scheduler", lambda: None)
    monkeypatch.setattr(
        "app.core.encryption.OSKeyringAdapter",
        lambda: _FakeKeyring(),
    )

    def _override_get_db():
        yield db_session

    def _override_enc():
        return EncryptionService(_FakeKeyring(), auto_provision=False)

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_encryption_service] = _override_enc
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _auth(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/v1/auth/session")
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def test_gmail_missing_credentials_and_oauth_denial(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    headers = _auth(client)
    monkeypatch.setenv("GMAIL_CLIENT_ID", "")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "")
    from app.core.config import get_settings
    get_settings.cache_clear()

    st = client.get("/api/v1/oauth/gmail/status", headers=headers).json()
    assert st["connected"] is False
    assert st["status"] == "configuration_required"

    denied = client.get("/api/v1/oauth/gmail/callback?error=access_denied&state=abc")
    assert denied.status_code == 400
    assert denied.json()["detail"]["code"] == "OAUTH_DENIED"


def test_gmail_scope_normalization_and_state_validation(db_session: Session):
    assert email_service._normalize_scopes("https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/userinfo.email") == [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/userinfo.email",
    ]
    # Expired state
    email_service._OAUTH_PENDING_STATES["exp-state"] = ("verifier", datetime.now(UTC) - timedelta(minutes=1), None)
    with pytest.raises(PermissionError):
        email_service.exchange_gmail_code(db_session, "code123", "exp-state")


def test_html_only_nested_mime_and_multi_vacancy_parsing():
    html = """
    <html><head><style>.x{color:red}</style><script>alert(1)</script></head><body>
    <p>Software Engineer Intern at Acme Labs - ₹15,000/month in Mumbai (Hybrid)
    <a href="https://internshala.com/internship/detail/acmelabs-101">Apply</a></p>
    <p>Backend Python Intern at Beta Corp - ₹12,000/month Remote
    <a href="https://internshala.com/internship/detail/betacorp-202">Apply</a></p>
    <a href="https://internshala.com/unsubscribe?id=1">Unsubscribe</a>
    </body></html>
    """
    b64_html = base64.urlsafe_b64encode(html.encode("utf-8")).decode("ascii").rstrip("=")
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {
                "mimeType": "multipart/alternative",
                "parts": [{"mimeType": "text/html", "body": {"data": b64_html}}],
            }
        ],
    }
    text, links = extract_mime_content(payload)
    assert "alert(1)" not in text
    assert all("unsubscribe" not in href for href, _ in links)
    assert len(links) == 2

    vacancies = parse_job_alert_email_multi(
        subject="New Internships",
        body_text=text,
        html_links=links,
        sender="Internshala Alerts <alerts@internshala.com>",
        gmail_message_id="msg-1",
        gmail_thread_id="thr-1",
    )
    assert len(vacancies) == 2
    assert vacancies[0].employer_name == "Acme Labs"
    assert vacancies[0].stipend_min == 15000
    assert vacancies[0].compensation_period == "monthly"
    assert vacancies[1].employer_name == "Beta Corp"
    assert vacancies[1].external_posting_id == "betacorp-202"


def test_sender_validation_and_promotional_rejection():
    assert detect_sender_platform("Naukri <alerts@naukri.com>") == "naukri"
    assert detect_sender_platform("Spoof <alerts@evil-naukri.com>") is None
    assert is_promotional_email("Complete your profile today!", "Body") is True


def test_unified_mapping_preserves_unknowns_and_rejects_missing_identity():
    # Missing employer -> None (never fabricates)
    missing = ParsedVacancy(source_platform="naukri", title="Python Intern", employer_name=None)
    assert discovery_service.convert_parsed_vacancy_to_normalized_record(missing) is None

    # Unknown employment_type & unknown stipend_period preserved
    v = ParsedVacancy(
        source_platform="naukri",
        title="Data Analyst",
        employer_name="RealCorp",
        employment_type="unknown",
        stipend_min=10000,
        currency="INR",
        compensation_period="unknown",
        description="Analyze data",
        original_posting_url="https://www.naukri.com/job-listings-12345",
    )
    rec = discovery_service.convert_parsed_vacancy_to_normalized_record(v)
    assert rec is not None
    assert rec.employment_type == "unknown"
    assert rec.stipend_period == "unknown"
    assert rec.description_text == "Analyze data"
    assert rec.original_posting_url == "https://www.naukri.com/job-listings-12345"
    assert rec.posted_at is None


def test_internal_communications_not_classified_as_internship():
    vacancies = parse_job_alert_email_multi(
        subject="New Opening",
        body_text="Internal Communications Specialist at CorpX in Mumbai",
        sender="Naukri <alerts@naukri.com>",
    )
    assert len(vacancies) == 1
    assert vacancies[0].employment_type == "unknown"


def test_manual_multi_listing_alert_ingest_endpoint(client: TestClient, db_session: Session):
    headers = _auth(client)
    resp = client.post(
        "/api/v1/email/alerts/ingest",
        headers=headers,
        json={
            "subject": "Internshala Alerts",
            "sender": "alerts@internshala.com",
            "body": (
                "Python Intern at AlphaTech - ₹15,000/month in Mumbai\n\n"
                "ML Intern at BetaAI - ₹20,000/month Remote"
            ),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ingested"
    assert data["ingested_count"] == 2


def test_same_account_vs_different_account_refresh_token_isolation(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    enc = EncryptionService(_FakeKeyring(), auto_provision=False)
    monkeypatch.setattr("app.core.encryption.OSKeyringAdapter", lambda: _FakeKeyring())

    # Seed existing connection for user1@gmail.com with refresh_token "rt-user1"
    conn = OAuthConnection(
        provider="gmail",
        account_email="user1@gmail.com",
        scopes="https://www.googleapis.com/auth/gmail.readonly",
        encrypted_tokens=enc.encrypt(json.dumps({"access_token": "at-1", "refresh_token": "rt-user1"})),
        revoked=False,
    )
    db_session.add(conn)
    db_session.commit()

    # Mock Google token + userinfo for user2@gmail.com WITHOUT refresh_token
    class _MockResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, data=None, **kwargs):
            return _MockResp(200, {"access_token": "at-user2", "expires_in": 3600, "scope": "https://www.googleapis.com/auth/gmail.readonly"})

        def get(self, url, headers=None, **kwargs):
            return _MockResp(200, {"email": "user2@gmail.com"})

    monkeypatch.setattr("httpx.Client", _MockClient)
    email_service._OAUTH_PENDING_STATES["st-u2"] = ("ver", datetime.now(UTC) + timedelta(minutes=5), None)
    res = email_service.exchange_gmail_code(db_session, "code-u2", "st-u2")
    assert res["account_email"] == "user2@gmail.com"

    updated = db_session.query(OAuthConnection).filter_by(provider="gmail").one()
    toks = json.loads(enc.decrypt(updated.encrypted_tokens or ""))
    # Must NOT inherit user1's refresh token
    assert toks.get("refresh_token") is None


def test_distinct_posting_ids_with_identical_title_and_company_remain_distinct(db_session: Session):
    rec1 = discovery_service.NormalizedJobRecord(
        source_name="naukri",
        external_job_id="naukri-111",
        company_name="SameCorp",
        title="Software Engineer Intern",
        location_text="Mumbai",
        employment_type="internship",
        description_text="Team A",
    )
    rec2 = discovery_service.NormalizedJobRecord(
        source_name="naukri",
        external_job_id="naukri-222",
        company_name="SameCorp",
        title="Software Engineer Intern",
        location_text="Mumbai",
        employment_type="internship",
        description_text="Team B",
    )
    j1, new1 = discovery_service.ingest_normalized_job(db_session, rec1, source_platform="naukri")
    j2, new2 = discovery_service.ingest_normalized_job(db_session, rec2, source_platform="naukri")
    assert new1 is True
    assert new2 is True
    assert j1.id != j2.id


def test_oauth_session_binding_rejects_mismatched_session(db_session: Session):
    email_service._OAUTH_PENDING_STATES["sess-state"] = (
        "verifier",
        datetime.now(UTC) + timedelta(minutes=5),
        "session-A",
    )
    with pytest.raises(PermissionError, match="initiating session"):
        email_service.exchange_gmail_code(db_session, "code-1", "sess-state", session_id="session-B")


def test_worker_platform_search_blocked_outcome_and_request_preservation(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    from app.models.discovery import Platform, Task
    from app.models.foundation import SystemSetting
    from app.services import platform_service, scheduler

    platform_service.ensure_platforms_seeded(db_session)
    db_session.add(SystemSetting(key="discovery_enabled", value_bool=True))
    task = Task(
        task_type="platform_search",
        payload_json=json.dumps({
            "request": {"platform_ids": ["naukri"], "retrieval_methods": ["email_alerts"], "lookback_days": 7},
            "progress": {},
        }),
        status="pending",
    )
    db_session.add(task)
    db_session.commit()

    class _SessionCtx:
        def __enter__(self):
            return db_session

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(scheduler, "get_session_factory", lambda: (lambda: _SessionCtx()))
    monkeypatch.setattr("app.core.encryption.OSKeyringAdapter", lambda: _FakeKeyring())

    res = scheduler.execute_platform_search_sync(task.id)
    assert res["status"] == "blocked"
    assert res["outcome"] == "blocked"
    plat = db_session.query(Platform).filter_by(platform_id="naukri").one()
    assert plat.last_successful_search is None


def test_oauth_callback_http_session_binding_valid_missing_mismatched(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("GMAIL_CLIENT_ID", "cid-test")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "csec-test")
    from app.core.config import get_settings
    get_settings.cache_clear()

    class _MockResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, data=None, **kwargs):
            return _MockResp(200, {"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600, "scope": "https://www.googleapis.com/auth/gmail.readonly"})

        def get(self, url, headers=None, **kwargs):
            return _MockResp(200, {"email": "verified@gmail.com"})

    monkeypatch.setattr("httpx.Client", _MockClient)

    # 1. Initiate OAuth as session A
    headers_a = _auth(client)
    start_res = client.post("/api/v1/oauth/gmail/start", headers=headers_a)
    assert start_res.status_code == 200
    state_a = start_res.json()["state"]

    # 2. Missing session cookie -> rejected 400
    client.cookies.clear()
    missing_res = client.get(f"/api/v1/oauth/gmail/callback?code=c1&state={state_a}")
    assert missing_res.status_code == 400
    assert "initiating session" in missing_res.json()["detail"]["message"]

    # 3. Mismatched session cookie -> rejected 400
    email_service._OAUTH_PENDING_STATES["st-mismatch"] = ("ver", datetime.now(UTC) + timedelta(minutes=5), "sess-A")
    client.cookies.set("cp_session", "sess-B")
    mismatch_res = client.get("/api/v1/oauth/gmail/callback?code=c1&state=st-mismatch")
    assert mismatch_res.status_code == 400
    assert "initiating session" in mismatch_res.json()["detail"]["message"]

    # 4. Valid matching session cookie -> 200 connected
    email_service._OAUTH_PENDING_STATES["st-valid"] = ("ver", datetime.now(UTC) + timedelta(minutes=5), "sess-A")
    client.cookies.set("cp_session", "sess-A")
    ok_res = client.get("/api/v1/oauth/gmail/callback?code=c1&state=st-valid")
    assert ok_res.status_code == 200
    assert ok_res.json()["account_email"] == "verified@gmail.com"


def test_worker_multipage_partial_sync_and_immutable_window(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    from app.models.discovery import Platform, Task
    from app.models.foundation import SystemSetting
    from app.services import platform_service, scheduler

    enc = EncryptionService(_FakeKeyring(), auto_provision=False)
    monkeypatch.setattr("app.core.encryption.OSKeyringAdapter", lambda: _FakeKeyring())

    platform_service.ensure_platforms_seeded(db_session)
    db_session.add(SystemSetting(key="discovery_enabled", value_bool=True))
    db_session.add(
        OAuthConnection(
            provider="gmail",
            account_email="me@gmail.com",
            scopes="https://www.googleapis.com/auth/gmail.readonly",
            encrypted_tokens=enc.encrypt(json.dumps({
                "access_token": "at-valid",
                "refresh_token": "rt-valid",
                "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            })),
            revoked=False,
        )
    )
    t1 = Task(
        task_type="platform_search",
        payload_json=json.dumps({
            "request": {"platform_ids": ["naukri"], "retrieval_methods": ["email_alerts"], "lookback_days": 7},
            "progress": {},
        }),
        status="pending",
    )
    db_session.add(t1)
    db_session.commit()

    recorded_queries: list[tuple[str, str | None]] = []

    class _MockResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url, headers=None, params=None, **kwargs):
            if url.endswith("/messages"):
                q = (params or {}).get("q", "")
                pt = (params or {}).get("pageToken")
                recorded_queries.append((q, pt))
                if pt is None:
                    return _MockResp(200, {"messages": [{"id": "m1"}], "nextPageToken": "p2"})
                return _MockResp(200, {"messages": [{"id": "m2"}]})
            msg_id = url.rsplit("/", 1)[-1]
            body_txt = (
                "Python Intern at PageOneCo in Mumbai"
                if msg_id == "m1"
                else "Backend Intern at PageTwoCo in Mumbai"
            )
            b64 = base64.urlsafe_b64encode(body_txt.encode("utf-8")).decode("ascii").rstrip("=")
            return _MockResp(200, {
                "id": msg_id,
                "threadId": f"thr-{msg_id}",
                "internalDate": str(int(datetime.now(UTC).timestamp() * 1000)),
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "Subject", "value": "Job Alert"},
                        {"name": "From", "value": "Naukri <alerts@naukri.com>"},
                    ],
                    "body": {"data": b64},
                },
            })

    class _SessionCtx:
        def __enter__(self):
            return db_session

        def __exit__(self, *args):
            pass

    monkeypatch.setattr("httpx.Client", _MockClient)
    monkeypatch.setattr(scheduler, "get_session_factory", lambda: (lambda: _SessionCtx()))
    # Force 1 page per run so Run 1 stops with nextPageToken="p2"
    orig_sync = email_service.sync_gmail_job_alerts
    monkeypatch.setattr(
        email_service,
        "sync_gmail_job_alerts",
        lambda db, pids, **kw: orig_sync(db, pids, max_pages=1, **kw),
    )

    # Run 1 -> partial
    res1 = scheduler.execute_platform_search_sync(t1.id)
    assert res1["status"] == "partial"
    assert res1["outcome"] == "partial"
    plat = db_session.query(Platform).filter_by(platform_id="naukri").one()
    conn = db_session.query(OAuthConnection).filter_by(account_email="me@gmail.com").one()
    sync_state = db_session.query(GmailSyncState).filter_by(platform_id="naukri").one()
    assert plat.last_successful_search is None
    assert conn.last_synced_at is None
    assert sync_state.next_page_token == "p2"
    assert sync_state.window_after_ts is not None
    assert sync_state.window_before_ts is not None
    orig_before_ts = sync_state.window_before_ts

    # Run 2 (even later in time) -> resumes page 2 with exact same query window, completes at orig_before_ts
    t2 = Task(
        task_type="platform_search",
        payload_json=json.dumps({
            "request": {"platform_ids": ["naukri"], "retrieval_methods": ["email_alerts"], "lookback_days": 7},
            "progress": {},
        }),
        status="pending",
    )
    db_session.add(t2)
    db_session.commit()

    res2 = scheduler.execute_platform_search_sync(t2.id)
    assert res2["status"] == "completed"
    assert recorded_queries[0][0] == recorded_queries[1][0]
    assert recorded_queries[1][1] == "p2"
    assert plat.last_successful_search is not None
    assert conn.last_synced_at is not None
    assert sync_state.next_page_token is None
    assert sync_state.last_successful_checkpoint_ts == orig_before_ts


def test_rejects_malformed_sentences_and_locations_as_title_or_employer():
    from app.services.alert_parser import is_valid_employer_name, is_valid_job_title

    assert is_valid_job_title("Must be comfortable working from the office") is False
    assert is_valid_employer_name("Malad West") is False
    assert is_valid_job_title("for enthusiastic and passionate Flutter Developers to join our development team") is False
    assert is_valid_employer_name("Crayon Infotech Pvt. Ltd. The ideal candidates should have a") is False

    # Valid Naukri / Indeed / Unstop examples
    assert is_valid_job_title("Flutter Developer Intern") is True
    assert is_valid_employer_name("Crayon Infotech Pvt. Ltd.") is True

    malformed_email = (
        "Must be comfortable working from the office at Malad West\n\n"
        "for enthusiastic and passionate Flutter Developers to join our development team at "
        "Crayon Infotech Pvt. Ltd. The ideal candidates should have a\n\n"
        "Flutter Developer Intern at Crayon Infotech Pvt. Ltd. - ₹12,000/month in Mumbai"
    )
    vacancies = parse_job_alert_email_multi(
        subject="Naukri Job Alert",
        body_text=malformed_email,
        sender="Naukri <alerts@naukri.com>",
    )
    assert len(vacancies) == 1
    assert vacancies[0].title == "Flutter Developer Intern"
    assert vacancies[0].employer_name == "Crayon Infotech Pvt. Ltd"
