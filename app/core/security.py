import hmac
import secrets

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings

SESSION_COOKIE_NAME = "cp_session"
CSRF_COOKIE_NAME = "cp_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

# In-memory local session store (single-user local-first)
_ACTIVE_SESSIONS: dict[str, str] = {}


def create_local_session() -> tuple[str, str]:
    """Create a new local session ID and bound CSRF token."""
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    _ACTIVE_SESSIONS[session_id] = csrf_token
    return session_id, csrf_token


def clear_local_sessions() -> None:
    _ACTIVE_SESSIONS.clear()


def validate_host_and_origin(request: Request, settings: Settings) -> None:
    """Reject non-loopback Host or untrusted Origin headers."""
    host_header = request.headers.get("host", "").split(":")[0].lower()
    if host_header and host_header not in settings.allowed_hosts_list:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "INVALID_HOST", "message": "Host header not allowed"},
        )

    origin = request.headers.get("origin")
    if origin is not None:
        if origin.lower() not in settings.allowed_origins_list:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "INVALID_ORIGIN", "message": "Origin header not allowed"},
            )


def require_session(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str:
    """Verify local session cookie and CSRF token on state-changing methods."""
    validate_host_and_origin(request, settings)
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id or session_id not in _ACTIVE_SESSIONS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Valid local session required"},
        )

    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        expected_csrf = _ACTIVE_SESSIONS[session_id]
        provided_csrf = request.headers.get(CSRF_HEADER_NAME, "")
        if not provided_csrf or not hmac.compare_digest(expected_csrf, provided_csrf):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "CSRF_FAILED", "message": "Missing or invalid CSRF token"},
            )
    return session_id
