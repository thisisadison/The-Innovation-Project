"""Lightweight two-role (Viewer + Admin) signed-cookie authentication for the dashboard."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from backend.config import Settings, get_settings

SESSION_COOKIE_NAME = "innovation_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600
MAX_LOGIN_FAILURES = 10
LOGIN_WINDOW_SECONDS = 300

_PUBLIC_API_PATHS = frozenset({
    "/api/health",
    "/api/auth/me",
    "/api/auth/login",
    "/api/auth/logout",
})
_VIEWER_ALLOWED_WRITE_PATHS = frozenset({"/api/i18n/translate"})
_VALID_ROLES = frozenset({"admin", "viewer"})

_RATE_LOCK = threading.Lock()
_FAILED_LOGINS: dict[str, deque[float]] = defaultdict(deque)


def _signing_key(settings: Settings) -> bytes:
    if settings.dashboard_auth_secret:
        return hashlib.sha256(settings.dashboard_auth_secret.encode("utf-8")).digest()
    material = f"innovation-dashboard-auth-v1|{settings.dashboard_admin_password or ''}|{settings.dashboard_view_password or ''}"
    return hashlib.sha256(material.encode("utf-8")).digest()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + padding)


def verify_password(password: str, settings: Settings) -> str | None:
    """Return 'admin', 'viewer', or None using constant-time comparisons."""
    candidate = password.encode("utf-8")
    if settings.dashboard_admin_password and hmac.compare_digest(
        candidate, settings.dashboard_admin_password.encode("utf-8")
    ):
        return "admin"
    if settings.dashboard_view_password and hmac.compare_digest(
        candidate, settings.dashboard_view_password.encode("utf-8")
    ):
        return "viewer"
    return None


def create_session_token(role: str, settings: Settings, *, now: int | None = None) -> str:
    """Create a stateless HMAC-SHA256 signed session token."""
    if role not in _VALID_ROLES:
        raise ValueError(f"Unsupported role: {role}")
    issued_now = int(time.time()) if now is None else int(now)
    payload = {"role": role, "exp": issued_now + SESSION_TTL_SECONDS}
    encoded = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_signing_key(settings), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def parse_session_token(token: str | None, settings: Settings, *, now: int | None = None) -> str | None:
    """Validate token signature, expiry, and role; return role or None."""
    if not token or "." not in token:
        return None
    encoded, provided_sig = token.rsplit(".", 1)
    expected_sig = hmac.new(_signing_key(settings), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(encoded).decode("utf-8"))
    except Exception:
        return None
    role = payload.get("role")
    exp = payload.get("exp")
    if role not in _VALID_ROLES or not isinstance(exp, (int, float)):
        return None
    current = int(time.time()) if now is None else int(now)
    if exp <= current:
        return None
    return str(role)


def _prune_locked(ip: str, now: float) -> deque[float]:
    bucket = _FAILED_LOGINS[ip]
    cutoff = now - LOGIN_WINDOW_SECONDS
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    return bucket


def is_rate_limited(ip: str, *, now: float | None = None) -> bool:
    ts = time.monotonic() if now is None else now
    with _RATE_LOCK:
        bucket = _prune_locked(ip, ts)
        return len(bucket) >= MAX_LOGIN_FAILURES


def record_login_failure(ip: str, *, now: float | None = None) -> None:
    ts = time.monotonic() if now is None else now
    with _RATE_LOCK:
        bucket = _prune_locked(ip, ts)
        bucket.append(ts)


def clear_login_failures(ip: str) -> None:
    with _RATE_LOCK:
        _FAILED_LOGINS.pop(ip, None)


def reset_rate_limiter() -> None:
    with _RATE_LOCK:
        _FAILED_LOGINS.clear()


class DashboardAuthMiddleware(BaseHTTPMiddleware):
    """Enforce Viewer (read-only) and Admin (full) access when passwords are configured."""

    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        if not settings.auth_enabled:
            request.state.auth_role = "admin"
            return await call_next(request)

        path = request.url.path
        if not path.startswith("/api/") or request.method == "OPTIONS" or path in _PUBLIC_API_PATHS:
            return await call_next(request)

        role = parse_session_token(request.cookies.get(SESSION_COOKIE_NAME), settings)
        if role is None:
            return JSONResponse({"detail": "Authentication required."}, status_code=401)

        if role != "admin":
            # AI Detection runs locally on existing weights (free for Viewers)
            is_ai_detection = path.startswith("/api/ai-detection")
            # Ethics Check remains Admin-only
            if path.startswith("/api/ethics"):
                return JSONResponse({"detail": "Admin access required."}, status_code=403)
            # Live force-refresh triggers external OpenAlex calls
            if path == "/api/cns/topic-authors" and request.query_params.get("refresh", "").lower() in {"1", "true", "yes"}:
                return JSONResponse({"detail": "Admin access required."}, status_code=403)
            # Block all mutations except AI Detection and cached UI translation lookup
            if request.method not in {"GET", "HEAD"} and not is_ai_detection and path not in _VIEWER_ALLOWED_WRITE_PATHS:
                return JSONResponse({"detail": "Admin access required."}, status_code=403)

        request.state.auth_role = role
        return await call_next(request)
