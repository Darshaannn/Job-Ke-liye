import base64
import hashlib
import json
import logging
import re
import secrets
import urllib.parse
from datetime import UTC, datetime, timedelta
from abc import ABC, abstractmethod
import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.email import EmailApproval, EmailAttempt, OAuthConnection
from app.models.outreach import Contact, OutreachDraft
from app.services import profile_service
from app.core.config import get_settings

logger = logging.getLogger("careerpilot.email")

# In-memory PKCE state storage: state -> (code_verifier, expires_at, session_id)
_OAUTH_PENDING_STATES: dict[str, tuple[str, datetime, str | None]] = {}


class EmailSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: int
    idempotency_key: str = Field(min_length=8, max_length=64)
    approval_nonce: str | None = Field(default=None, max_length=64)


class EmailApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: int


class EmailSendResult(BaseModel):
    attempt_id: int
    status: str
    provider_message_id: str | None = None
    detail: str = ""


class InboundEmailParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(max_length=300)
    body_text: str = Field(max_length=10000)


class InboundEmailClassification(BaseModel):
    category: str
    requires_human_review: bool = True


class EmailTransport(ABC):
    @abstractmethod
    def send(self, recipient: str, subject: str, body: str) -> str:
        """Send email and return provider message ID, or raise TimeoutError/RuntimeError."""


class FakeEmailTransport(EmailTransport):
    """Test transport used during automated testing."""

    def __init__(self, should_timeout: bool = False) -> None:
        self.should_timeout = should_timeout
        self.sent: list[tuple[str, str, str]] = []

    def send(self, recipient: str, subject: str, body: str) -> str:
        if self.should_timeout:
            raise TimeoutError("Provider timeout; outcome ambiguous")
        self.sent.append((recipient, subject, body))
        return f"fake-msg-{len(self.sent)}"


class GmailTransport(EmailTransport):
    """Production Gmail API transport using OAuth tokens."""

    def __init__(self, access_token: str | None = None) -> None:
        self.access_token = access_token

    def send(self, recipient: str, subject: str, body: str) -> str:
        if not self.access_token:
            raise PermissionError("Gmail account not authorized or token expired. Please connect in Settings.")
        import httpx

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        # Compose RFC 2822 message encoded in base64url
        import base64
        from email.mime.text import MIMEText

        msg = MIMEText(body, "plain", "utf-8")
        msg["To"] = recipient
        msg["Subject"] = subject
        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers=headers,
                json={"raw": raw_b64},
            )
            if resp.status_code == 200:
                data = resp.json()
                return str(data.get("id", f"gmail-{datetime.now(UTC).timestamp()}"))
            elif resp.status_code in {408, 504}:
                raise TimeoutError("Gmail API timed out; outcome ambiguous.")
            else:
                raise RuntimeError(f"Gmail API error ({resp.status_code}): {resp.text[:200]}")


def _normalize_scopes(scope_str: str) -> list[str]:
    return [s.strip() for s in scope_str.replace(",", " ").split() if s.strip()]


def get_gmail_status(db: Session) -> dict[str, object]:
    conn = db.scalar(
        select(OAuthConnection)
        .where(OAuthConnection.provider == "gmail")
        .order_by(OAuthConnection.id.desc())
    )
    settings = get_settings()
    has_creds = bool(settings.gmail_client_id and settings.gmail_client_secret)
    if not has_creds:
        return {
            "connected": False,
            "status": "configuration_required",
            "account_email": None,
            "scopes": [],
            "last_synced_at": None,
            "has_credentials": False,
            "setup_instructions": (
                "1. Create a Google Cloud Project and enable the Gmail API.\n"
                "2. Configure the OAuth consent screen (External/Testing) and add your Gmail as a Test User.\n"
                "3. Create a Desktop OAuth 2.0 Client ID.\n"
                "4. Set GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and GMAIL_REDIRECT_URI in .env.\n"
                "Note: In Testing mode, refresh tokens expire after 7 days."
            ),
        }

    if not conn or conn.revoked or not conn.encrypted_tokens:
        return {
            "connected": False,
            "status": "disconnected" if (conn and conn.revoked) else "ready_to_connect",
            "account_email": None,
            "scopes": [],
            "last_synced_at": None,
            "has_credentials": True,
            "setup_instructions": None,
        }

    granted_scopes = _normalize_scopes(conn.scopes or "")
    has_readonly = "https://www.googleapis.com/auth/gmail.readonly" in granted_scopes
    if not has_readonly or not conn.account_email:
        return {
            "connected": False,
            "status": "reauthorization_required",
            "account_email": conn.account_email,
            "scopes": granted_scopes,
            "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
            "has_credentials": True,
            "setup_instructions": "Gmail read-only permission is missing. Please reconnect Gmail.",
        }

    return {
        "connected": True,
        "status": "authorized",
        "account_email": conn.account_email,
        "scopes": granted_scopes,
        "send_ready": "https://www.googleapis.com/auth/gmail.send" in granted_scopes,
        "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
        "has_credentials": True,
        "setup_instructions": None,
    }


def initiate_gmail_oauth(db: Session, session_id: str | None = None) -> dict[str, str]:
    """Generates Google OAuth 2.0 authorization URL with PKCE (RFC 7636)."""
    settings = get_settings()
    client_id = settings.gmail_client_id
    if not client_id or not settings.gmail_client_secret:
        raise ValueError("GMAIL_CLIENT_ID or GMAIL_CLIENT_SECRET not configured in .env")

    # Generate PKCE verifier and challenge
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
        .decode("ascii")
        .rstrip("=")
    )
    state = secrets.token_urlsafe(32)
    _OAUTH_PENDING_STATES[state] = (code_verifier, datetime.now(UTC) + timedelta(minutes=10), session_id)

    # Use least-privilege scopes: read-only for alert sync, send only when approved
    scopes = [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/userinfo.email",
    ]
    params = {
        "client_id": client_id,
        "redirect_uri": settings.gmail_redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
    return {"auth_url": auth_url, "state": state}


def exchange_gmail_code(db: Session, code: str, state: str, session_id: str | None = None) -> dict[str, object]:
    """Exchanges OAuth authorization code for access and refresh tokens using PKCE."""
    from app.core.encryption import EncryptionService, OSKeyringAdapter

    pending = _OAUTH_PENDING_STATES.pop(state, None)
    if not pending:
        raise PermissionError("Invalid or expired OAuth state parameter")
    code_verifier, expires_at, bound_session = pending
    if datetime.now(UTC) > expires_at:
        raise PermissionError("OAuth state expired; please restart authorization")
    if bound_session and bound_session != session_id:
        raise PermissionError("OAuth state does not match initiating session")

    settings = get_settings()
    token_url = "https://oauth2.googleapis.com/token"
    data = {
        "client_id": settings.gmail_client_id,
        "client_secret": settings.gmail_client_secret,
        "code": code,
        "code_verifier": code_verifier,
        "grant_type": "authorization_code",
        "redirect_uri": settings.gmail_redirect_uri,
    }

    with httpx.Client(timeout=10.0) as client:
        resp = client.post(token_url, data=data)
        if resp.status_code != 200:
            raise RuntimeError(f"Google token exchange failed ({resp.status_code}): {resp.text[:200]}")
        token_data = resp.json()

    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    expires_in = int(token_data.get("expires_in", 3600))
    token_expires_at = (datetime.now(UTC) + timedelta(seconds=expires_in)).isoformat()
    scope_str = token_data.get("scope", "")

    # Retrieve actual verified user email (never fabricate)
    user_email: str | None = None
    if access_token:
        with httpx.Client(timeout=10.0) as client:
            user_resp = client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if user_resp.status_code == 200:
                user_email = user_resp.json().get("email")

    if not user_email:
        raise RuntimeError("Could not verify connected Gmail account email from Google userinfo.")

    # Encrypt OAuth tokens before storing; preserve existing refresh_token ONLY for the same verified account
    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
    conn = db.scalar(select(OAuthConnection).where(OAuthConnection.provider == "gmail"))
    if (
        not refresh_token
        and conn
        and conn.account_email == user_email
        and conn.encrypted_tokens
        and not conn.revoked
    ):
        try:
            prev_data = json.loads(enc.decrypt(conn.encrypted_tokens))
            refresh_token = prev_data.get("refresh_token")
        except Exception:
            pass

    token_json = json.dumps({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": token_expires_at,
    })
    encrypted_payload = enc.encrypt(token_json)
    if conn is None:
        conn = OAuthConnection(
            provider="gmail",
            account_email=user_email,
            scopes=scope_str,
            encrypted_tokens=encrypted_payload,
            revoked=False,
        )
        db.add(conn)
    else:
        conn.account_email = user_email
        conn.scopes = scope_str
        conn.encrypted_tokens = encrypted_payload
        conn.revoked = False
        conn.updated_at = datetime.now(UTC)

    profile_service.record_audit(db, "OAUTH_CONNECTED", f"Connected Gmail account {user_email}")
    db.flush()
    return {"status": "connected", "account_email": user_email}


def get_valid_gmail_access_token(db: Session, force_refresh: bool = False, required_scope: str = "gmail.readonly") -> str:
    """Decrypts Gmail tokens and refreshes access_token if expired or force_refresh=True."""
    from app.core.encryption import EncryptionService, OSKeyringAdapter

    conn = db.scalar(select(OAuthConnection).where(OAuthConnection.provider == "gmail", OAuthConnection.revoked == False))
    if not conn or not conn.encrypted_tokens:
        raise PermissionError("Gmail is not connected.")

    granted_scopes = _normalize_scopes(conn.scopes or "")
    full_scope = required_scope if required_scope.startswith("http") else f"https://www.googleapis.com/auth/{required_scope}"
    if full_scope not in granted_scopes and required_scope not in granted_scopes:
        raise PermissionError(f"Gmail scope '{required_scope}' is missing; please reconnect Gmail.")

    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
    token_data = json.loads(enc.decrypt(conn.encrypted_tokens))
    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    expires_at_str = token_data.get("expires_at")

    needs_refresh = force_refresh
    if not access_token:
        needs_refresh = True
    elif expires_at_str:
        try:
            exp_dt = datetime.fromisoformat(expires_at_str)
            if datetime.now(UTC) >= exp_dt - timedelta(seconds=60):
                needs_refresh = True
        except Exception:
            needs_refresh = True

    if not needs_refresh:
        return str(access_token)

    if not refresh_token:
        raise PermissionError("Gmail access token expired and no refresh token is available; please reconnect.")

    settings = get_settings()
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            if "invalid_grant" in resp.text.lower():
                conn.revoked = True
                db.flush()
                raise PermissionError("Gmail authorization expired or revoked (invalid_grant); please reconnect Gmail.")
            raise RuntimeError(f"Gmail token refresh failed ({resp.status_code})")
        refreshed = resp.json()

    new_access = refreshed.get("access_token")
    if not new_access or not isinstance(new_access, str):
        raise RuntimeError("Gmail token refresh did not return a valid access_token.")
    if refreshed.get("refresh_token"):
        token_data["refresh_token"] = refreshed.get("refresh_token")
    expires_in = int(refreshed.get("expires_in", 3600))
    token_data["access_token"] = new_access
    token_data["expires_at"] = (datetime.now(UTC) + timedelta(seconds=expires_in)).isoformat()
    conn.encrypted_tokens = enc.encrypt(json.dumps(token_data))
    conn.updated_at = datetime.now(UTC)
    db.flush()
    return str(new_access)


def revoke_gmail_connection(db: Session) -> dict[str, object]:
    """Revokes Gmail OAuth token with Google and marks local connection revoked."""
    from app.core.encryption import EncryptionService, OSKeyringAdapter

    conn = db.scalar(select(OAuthConnection).where(OAuthConnection.provider == "gmail"))
    if not conn:
        return {"status": "not_connected", "remote_revoked": False}

    remote_revoked = False
    remote_error: str | None = None
    if conn.encrypted_tokens:
        try:
            enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)
            token_data = json.loads(enc.decrypt(conn.encrypted_tokens))
            tok = token_data.get("refresh_token") or token_data.get("access_token")
            if tok:
                with httpx.Client(timeout=8.0) as client:
                    resp = client.post("https://oauth2.googleapis.com/revoke", params={"token": tok})
                    if resp.status_code == 200:
                        remote_revoked = True
                    else:
                        remote_error = f"Remote revocation returned HTTP {resp.status_code}"
        except Exception as exc:
            remote_error = f"Remote revocation failed: {exc}"
            logger.warning("Gmail remote revocation warning: %s", exc)

    conn.revoked = True
    conn.encrypted_tokens = ""
    conn.updated_at = datetime.now(UTC)
    profile_service.record_audit(db, "OAUTH_REVOKED", "Revoked Gmail OAuth connection")
    db.flush()
    return {"status": "revoked", "remote_revoked": remote_revoked, "remote_error": remote_error}


PLATFORM_SENDER_FILTERS: dict[str, str] = {
    "internshala": "internshala.com",
    "unstop": "unstop.com",
    "naukri": "naukri.com",
    "indeed": "indeed.com",
    "wellfound": "wellfound.com OR angel.co",
    "workindia": "workindia.in",
}


def sync_gmail_job_alerts(
    db: Session,
    platform_ids: list[str] | None = None,
    lookback_days: int = 7,
    label_ids: list[str] | None = None,
    max_pages: int = 5,
    page_size: int = 25,
) -> dict[str, object]:
    """
    Scoped, paginated incremental Gmail read-only sync for authorized job-alert emails.
    - Scopes checkpoints by (account_email, platform_id, filter_hash).
    - Paginates via nextPageToken in bounded batches.
    - Deduplicates via ProcessedGmailMessage.
    - Never advances checkpoint on partial/failed batches.
    - Never sends email bodies to Groq.
    """
    from app.models.email import GmailSyncState, ProcessedGmailMessage
    from app.services.alert_parser import ParsedVacancy, extract_mime_content, parse_job_alert_email_multi

    conn = db.scalar(select(OAuthConnection).where(OAuthConnection.provider == "gmail", OAuthConnection.revoked == False))
    if not conn or not conn.account_email:
        raise PermissionError("Gmail is not connected.")

    access_token = get_valid_gmail_access_token(db)
    selected = platform_ids or list(PLATFORM_SENDER_FILTERS.keys())
    filter_sig = json.dumps({"lookback_days": lookback_days, "labels": sorted(label_ids or [])}, sort_keys=True)
    filter_hash = hashlib.sha256(filter_sig.encode("utf-8")).hexdigest()[:16]

    all_vacancies: list[ParsedVacancy] = []
    message_batches: list[dict[str, object]] = []
    messages_inspected = 0
    messages_processed = 0
    errors: list[str] = []
    sync_state_meta: dict[str, dict[str, object]] = {}

    for pid in selected:
        if pid not in PLATFORM_SENDER_FILTERS:
            continue

        sync_state = db.scalar(
            select(GmailSyncState).where(
                GmailSyncState.account_email == conn.account_email,
                GmailSyncState.platform_id == pid,
                GmailSyncState.filter_hash == filter_hash,
            )
        )
        if sync_state is None:
            sync_state = GmailSyncState(
                account_email=conn.account_email,
                platform_id=pid,
                filter_hash=filter_hash,
                processing_status="idle",
            )
            db.add(sync_state)
            db.flush()

        now_dt = datetime.now(UTC)
        sync_state.last_attempted_at = now_dt
        sync_state.processing_status = "running"
        sync_state.last_error = None

        # Immutable synchronization window across pagination and restart recovery
        if (
            sync_state.next_page_token
            and sync_state.window_after_ts is not None
            and sync_state.window_before_ts is not None
        ):
            after_ts = sync_state.window_after_ts
            before_ts = sync_state.window_before_ts
        else:
            if sync_state.last_successful_checkpoint_ts:
                after_ts = max(0, sync_state.last_successful_checkpoint_ts - 300)
            else:
                after_ts = int((now_dt - timedelta(days=max(1, lookback_days))).timestamp())
            before_ts = int(now_dt.timestamp())
            sync_state.window_after_ts = after_ts
            sync_state.window_before_ts = before_ts

        sender_filter = PLATFORM_SENDER_FILTERS[pid]
        q = f"from:({sender_filter}) after:{after_ts} before:{before_ts}"
        page_token: str | None = sync_state.next_page_token
        pages_fetched = 0
        max_received_ts = sync_state.last_successful_checkpoint_ts or 0
        platform_failed = False

        with httpx.Client(timeout=15.0) as client:
            while pages_fetched < max_pages:
                params: dict[str, object] = {"q": q, "maxResults": page_size}
                if page_token:
                    params["pageToken"] = page_token
                if label_ids:
                    params["labelIds"] = label_ids

                headers = {"Authorization": f"Bearer {access_token}"}
                list_resp = client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                    headers=headers,
                    params=params,  # type: ignore[arg-type]
                )
                if list_resp.status_code == 401:
                    access_token = get_valid_gmail_access_token(db, force_refresh=True)
                    headers = {"Authorization": f"Bearer {access_token}"}
                    list_resp = client.get(
                        "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                        headers=headers,
                        params=params,  # type: ignore[arg-type]
                    )

                if list_resp.status_code in {403, 429}:
                    err_msg = f"Gmail API rate limit or permission error ({list_resp.status_code}) for {pid}"
                    sync_state.processing_status = "error"
                    sync_state.last_error = err_msg
                    errors.append(err_msg)
                    platform_failed = True
                    break
                if list_resp.status_code != 200:
                    err_msg = f"Gmail messages.list failed ({list_resp.status_code}) for {pid}"
                    sync_state.processing_status = "error"
                    sync_state.last_error = err_msg
                    errors.append(err_msg)
                    platform_failed = True
                    break

                data = list_resp.json()
                messages = data.get("messages", [])
                for msg_ref in messages:
                    msg_id = msg_ref.get("id")
                    if not msg_id:
                        continue
                    messages_inspected += 1

                    already = db.scalar(
                        select(ProcessedGmailMessage).where(
                            ProcessedGmailMessage.account_email == conn.account_email,
                            ProcessedGmailMessage.platform_id == pid,
                            ProcessedGmailMessage.gmail_message_id == msg_id,
                        )
                    )
                    if already is not None:
                        continue

                    get_resp = client.get(
                        f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}",
                        headers=headers,
                        params={"format": "full"},
                    )
                    if get_resp.status_code != 200:
                        # Do not mark failed message as processed; preserve for retry
                        platform_failed = True
                        errors.append(f"Failed messages.get for {msg_id} ({get_resp.status_code})")
                        continue

                    msg_data = get_resp.json()
                    thread_id = msg_data.get("threadId", "")
                    internal_ms = msg_data.get("internalDate")
                    received_dt = (
                        datetime.fromtimestamp(int(internal_ms) / 1000.0, tz=UTC)
                        if internal_ms
                        else None
                    )
                    if received_dt:
                        max_received_ts = max(max_received_ts, int(received_dt.timestamp()))

                    payload = msg_data.get("payload", {})
                    hdrs = {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers", [])}
                    subject = hdrs.get("subject", "")
                    sender = hdrs.get("from", "")

                    body_text, html_links = extract_mime_content(payload)
                    parsed_list = parse_job_alert_email_multi(
                        subject=subject,
                        body_text=body_text,
                        html_links=html_links,
                        sender=sender,
                        platform_hint=pid,
                        gmail_message_id=msg_id,
                        gmail_thread_id=thread_id,
                        received_at=received_dt,
                    )
                    if not parsed_list:
                        from app.models.foundation import SystemSetting
                        from app.services.alert_parser import extract_vacancies_with_groq
                        consent_row = db.scalar(select(SystemSetting).where(SystemSetting.key == "cloud_ai_consent"))
                        groq_key = get_settings().groq_api_key
                        if consent_row and consent_row.value_bool and groq_key:
                            def _redact(s: str) -> str:
                                s = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", s)
                                return re.sub(r"\b\d{10,13}\b", "[REDACTED_PHONE]", s)

                            sanitized_subject = _redact(subject)
                            sanitized_body = _redact(body_text)
                            sanitized_links = [
                                (re.sub(r"([?&])(utm_[^=]+|tk|ref|token|sid)=[^&]*", "", href).rstrip("?&"), _redact(anc))
                                for href, anc in html_links
                            ]
                            groq_list = extract_vacancies_with_groq(
                                subject=sanitized_subject,
                                body_text=sanitized_body,
                                html_links=sanitized_links,
                                platform=pid,
                                groq_api_key=groq_key,
                            )
                            for gv in groq_list:
                                gv.gmail_message_id = msg_id
                                gv.gmail_thread_id = thread_id
                                gv.received_at = received_dt
                            parsed_list = groq_list
                    all_vacancies.extend(parsed_list)
                    message_batches.append({
                        "account_email": conn.account_email,
                        "platform_id": pid,
                        "message_id": msg_id,
                        "thread_id": thread_id,
                        "received_at": received_dt,
                        "vacancies": parsed_list,
                    })
                    messages_processed += 1

                pages_fetched += 1
                page_token = data.get("nextPageToken")
                if not page_token:
                    break

        sync_state_meta[pid] = {
            "sync_state_id": sync_state.id,
            "next_page_token": page_token,
            "checkpoint_ts": before_ts,
            "failed": platform_failed,
            "error": "; ".join(errors) if errors else None,
        }
        db.flush()

    return {
        "vacancies": all_vacancies,
        "message_batches": message_batches,
        "sync_state_meta": sync_state_meta,
        "messages_inspected": messages_inspected,
        "messages_processed": messages_processed,
        "errors": errors,
    }


def mark_gmail_message_processed(
    db: Session,
    account_email: str,
    platform_id: str,
    gmail_message_id: str,
    gmail_thread_id: str | None = None,
    received_at: datetime | None = None,
) -> None:
    """Persist ProcessedGmailMessage only after all extracted vacancies are ingested."""
    from app.models.email import ProcessedGmailMessage
    existing = db.scalar(
        select(ProcessedGmailMessage).where(
            ProcessedGmailMessage.account_email == account_email,
            ProcessedGmailMessage.platform_id == platform_id,
            ProcessedGmailMessage.gmail_message_id == gmail_message_id,
        )
    )
    if existing is None:
        db.add(
            ProcessedGmailMessage(
                account_email=account_email,
                platform_id=platform_id,
                gmail_message_id=gmail_message_id,
                gmail_thread_id=gmail_thread_id,
                received_at=received_at,
            )
        )


def finalize_gmail_sync_state(
    db: Session,
    sync_state_id: int,
    next_page_token: str | None,
    checkpoint_ts: int,
    failed: bool,
    error_msg: str | None = None,
) -> None:
    """Advance GmailSyncState checkpoint only when the batch succeeded without ingestion failures."""
    from app.models.email import GmailSyncState
    sync_state = db.get(GmailSyncState, sync_state_id)
    if not sync_state:
        return
    if failed:
        sync_state.processing_status = "error"
        sync_state.last_error = error_msg or "Sync or ingestion failed"
    else:
        sync_state.next_page_token = next_page_token
        if not next_page_token:
            sync_state.last_successful_checkpoint_ts = checkpoint_ts
            sync_state.window_after_ts = None
            sync_state.window_before_ts = None
            sync_state.processing_status = "completed"
            conn = db.scalar(select(OAuthConnection).where(OAuthConnection.account_email == sync_state.account_email))
            if conn:
                conn.last_synced_at = datetime.now(UTC)
        else:
            sync_state.processing_status = "partial_paginated"
    db.flush()



def parse_job_alert_email(subject: str, body: str, sender: str = "") -> dict[str, object] | None:
    """Extract job vacancy metadata from common Indian job alerts (LinkedIn, Internshala, Indeed, Naukri, Wellfound)."""
    text = f"{subject}\n{body}"
    lower = text.lower()

    # Determine alert provider
    provider = "email_alert"
    if "internshala" in lower or "internshala" in sender.lower():
        provider = "internshala"
    elif "linkedin" in lower or "linkedin" in sender.lower():
        provider = "linkedin_alert"
    elif "naukri" in lower or "naukri" in sender.lower():
        provider = "naukri"
    elif "indeed" in lower or "indeed" in sender.lower():
        provider = "indeed"
    elif "wellfound" in lower or "angel" in sender.lower():
        provider = "wellfound"

    # Identify job title and company patterns
    # e.g., "Hiring: Software Engineer Intern at Acme Corp" or "Acme Corp is hiring: AI Intern"
    title: str | None = None
    company: str | None = None

    patterns = [
        r"(?:hiring|new job|opening|internship):\s*(?P<title>[^,\n]+?)\s+(?:at|@)\s+(?P<company>[^,\n.]+)",
        r"(?P<company>[A-Za-z0-9\s&.-]+?)\s+is hiring\s+(?P<title>[^,\n.]+)",
        r"(?:role|position):\s*(?P<title>[^,\n]+?)(?:,\s*company:|\s+at)\s*(?P<company>[^,\n.]+)",
        r"apply to\s*(?P<title>[^,\n]+?)\s+at\s+(?P<company>[^,\n.]+)",
    ]
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            title = m.group("title").strip()
            company = m.group("company").strip()
            break

    if not title:
        # Fallback keyword extraction from subject
        for kw in ["software engineer intern", "full stack intern", "frontend intern", "backend intern", "ai intern", "machine learning intern", "data science intern", "python intern", "sde intern"]:
            if kw in lower:
                title = kw.title()
                break

    if not title:
        return None

    # Location and remote extraction
    loc: str = "unknown"
    is_explicit_india_remote = bool(
        re.search(r"\b(remote\s*in\s*india|remote,\s*india|india\s*remote|work from home\s*india)\b", lower)
    )
    for candidate_loc in ["mumbai", "navi mumbai", "thane", "pune", "bengaluru", "bangalore", "delhi", "hyderabad", "gurugram", "noida", "chennai"]:
        if re.search(rf"\b{candidate_loc}\b", lower):
            loc = candidate_loc.title()
            break

    if is_explicit_india_remote:
        loc = "Remote India"
        remote_scope = "remote_india"
    elif "remote" in lower:
        remote_scope = "unknown"  # Generic remote requires explicit verification of India eligibility
    else:
        remote_scope = "unknown"

    # Extract apply URL from email body
    url_match = re.search(r"https?://[^\s<>\"']+(?:job|apply|internship|view)[^\s<>\"']*", body, re.I)
    apply_url = url_match.group(0) if url_match else None

    # Stipend and compensation period extraction
    stipend_min: int | None = None
    stipend_period = "unknown"
    stipend_match = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+)(?:\s*(?:-|to)\s*([\d,]+))?", text, re.I)
    if stipend_match:
        try:
            stipend_min = int(stipend_match.group(1).replace(",", ""))
            if re.search(r"\b(per month|monthly|/mo|/month|pm)\b", text, re.I):
                stipend_period = "monthly"
            elif re.search(r"\b(per year|annually|/yr|/year|pa|lpa)\b", text, re.I):
                stipend_period = "yearly"
            elif re.search(r"\b(per hour|hourly|/hr|/hour)\b", text, re.I):
                stipend_period = "hourly"
            else:
                stipend_period = "unknown"
        except Exception:
            pass

    return {
        "provider": provider,
        "title": title[:120],
        "company": company[:120] if company else "Unknown Employer",
        "location": loc,
        "remote_scope": remote_scope,
        "stipend_min": stipend_min,
        "stipend_period": stipend_period,
        "apply_url": apply_url,
        "employment_type": "internship" if any(w in lower for w in ["intern", "internship", "trainee", "fellowship"]) else "unknown",
        "description": body[:4000],
    }



def create_email_approval(db: Session, draft_id: int) -> dict[str, object]:
    """Generates an atomic, single-use, recipient-bound approval for an outreach email."""
    from datetime import timedelta
    draft = db.get(OutreachDraft, draft_id)
    if draft is None:
        raise ValueError("Outreach draft not found")
    contact = db.get(Contact, draft.contact_id)
    if contact is None or not contact.email:
        raise ValueError("Contact email missing")
    if contact.opted_out or not contact.is_verified_hiring_contact:
        raise PermissionError("Contact is unverified or has opted out.")

    from app.models.foundation import Profile
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    revision = profile.revision if profile else 1
    body_hash = hashlib.sha256(draft.body_text.encode("utf-8")).hexdigest()
    nonce = secrets.token_hex(16)
    expires_at = datetime.now(UTC) + timedelta(minutes=15)

    approval = EmailApproval(
        draft_id=draft.id,
        recipient_email=contact.email,
        subject=draft.subject,
        body_hash=body_hash,
        candidate_revision=revision,
        nonce=nonce,
        expires_at=expires_at,
        consumed=False,
    )

    db.add(approval)
    profile_service.record_audit(db, "EMAIL_APPROVED", f"Generated approval for draft_id={draft.id}")
    db.flush()
    return {
        "approval_id": approval.id,
        "nonce": nonce,
        "recipient": contact.email,
        "expires_at": expires_at.isoformat(),
    }


def send_outreach_email(
    db: Session,
    req: EmailSendRequest,
    transport: EmailTransport,
) -> EmailSendResult:

    controls = profile_service.get_controls(db)
    if controls.outbound_kill_switch:
        raise PermissionError("Outbound kill switch is active; email sending blocked.")

    existing = db.scalar(
        select(EmailAttempt).where(EmailAttempt.idempotency_key == req.idempotency_key)
    )
    if existing is not None:
        raise PermissionError("Duplicate idempotency_key; refusing to resend.")

    draft = db.get(OutreachDraft, req.draft_id)
    if draft is None:
        raise ValueError("Outreach draft not found")
    contact = db.get(Contact, draft.contact_id)
    if contact is None or not contact.email:
        raise ValueError("Contact email missing")
    if contact.opted_out or not contact.is_verified_hiring_contact:
        raise PermissionError("Contact opted out or unverified.")

    from app.models.foundation import Profile
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    if not profile or profile.is_synthetic:
        raise PermissionError("Outreach email blocked: candidate profile is unconfigured or synthetic.")
    cand_revision = profile.revision

    # Require explicit, unconsumed approval bound to this draft and recipient
    if not controls.dry_run:
        if not req.approval_nonce:
            raise PermissionError("Outreach email sending requires user approval nonce.")
        approval = db.scalar(
            select(EmailApproval).where(
                EmailApproval.nonce == req.approval_nonce,
                EmailApproval.draft_id == draft.id,
                EmailApproval.consumed == False,
            )
        )
        if not approval:
            raise PermissionError("Approval nonce is invalid or already consumed.")
        expires_at = approval.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at < datetime.now(UTC):
            raise PermissionError("Approval nonce has expired.")
        if approval.candidate_revision != cand_revision:
            raise PermissionError("Candidate profile changed after approval was granted.")
        # Mark consumed atomically
        approval.consumed = True


    if controls.dry_run:

        attempt = EmailAttempt(
            draft_id=draft.id,
            idempotency_key=req.idempotency_key,
            recipient_email=contact.email,
            status="dry_run_ok",
            provider_message_id=None,
            error_detail="DRY_RUN=true; no provider call made",
        )
        db.add(attempt)
        profile_service.record_audit(db, "EMAIL_DRY_RUN", f"Dry-run email for draft_id={draft.id}")
        db.flush()
        return EmailSendResult(attempt_id=attempt.id, status="dry_run_ok", detail=attempt.error_detail)

    try:
        msg_id = transport.send(contact.email, draft.subject, draft.body_text)
        status_val = "confirmed"
        err = ""
    except TimeoutError as exc:
        msg_id = None
        status_val = "unconfirmed"
        err = str(exc)

    attempt = EmailAttempt(
        draft_id=draft.id,
        idempotency_key=req.idempotency_key,
        recipient_email=contact.email,
        status=status_val,
        provider_message_id=msg_id,
        error_detail=err,
    )
    db.add(attempt)
    profile_service.record_audit(db, "EMAIL_ATTEMPT", f"Email attempt status={status_val}")
    db.flush()
    return EmailSendResult(
        attempt_id=attempt.id,
        status=status_val,
        provider_message_id=msg_id,
        detail=err,
    )


def classify_inbound_email(req: InboundEmailParseRequest) -> InboundEmailClassification:
    text = f"{req.subject} {req.body_text}".lower()
    if "interview" in text or "schedule" in text:
        return InboundEmailClassification(category="interview", requires_human_review=True)
    if "assessment" in text or "coding test" in text:
        return InboundEmailClassification(category="assessment", requires_human_review=True)
    if "unfortunately" in text or "not moving forward" in text:
        return InboundEmailClassification(category="rejection", requires_human_review=False)
    if "received your application" in text or "thank you for applying" in text:
        return InboundEmailClassification(category="acknowledgement", requires_human_review=False)
    return InboundEmailClassification(category="unknown", requires_human_review=True)


def revoke_oauth(db: Session) -> dict[str, str]:
    rows = db.scalars(select(OAuthConnection).where(OAuthConnection.provider == "gmail")).all()
    for r in rows:
        r.revoked = True
    profile_service.record_audit(db, "OAUTH_REVOKED", "Revoked Gmail OAuth connection")
    db.flush()
    return {"status": "revoked"}
