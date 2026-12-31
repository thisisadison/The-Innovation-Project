"""Authentication endpoints for optional two-role (Viewer + Admin) login."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from backend.config import get_settings
from backend.services.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    clear_login_failures,
    create_session_token,
    is_rate_limited,
    parse_session_token,
    record_login_failure,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    password: str


def _client_ip(request: Request) -> str:
    return (request.client.host if request.client else "unknown").strip() or "unknown"


@router.get("/me")
def auth_me(request: Request) -> dict[str, Any]:
    """Return whether login is enabled and the caller's current role."""
    settings = get_settings()
    if not settings.auth_enabled:
        return {"auth_enabled": False, "authenticated": True, "role": "admin"}
    role = parse_session_token(request.cookies.get(SESSION_COOKIE_NAME), settings)
    return {"auth_enabled": True, "authenticated": role is not None, "role": role}


@router.post("/login")
def auth_login(payload: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    """Authenticate with either the Viewer or Admin password."""
    settings = get_settings()
    if not settings.auth_enabled:
        return {"auth_enabled": False, "authenticated": True, "role": "admin"}

    ip = _client_ip(request)
    if is_rate_limited(ip):
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again in 5 minutes.")

    role = verify_password(payload.password, settings)
    if role is None:
        record_login_failure(ip)
        raise HTTPException(status_code=401, detail="Invalid password.")

    clear_login_failures(ip)
    token = create_session_token(role, settings)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=SESSION_TTL_SECONDS,
        secure=request.url.scheme == "https",
    )
    return {"auth_enabled": True, "authenticated": True, "role": role}


@router.post("/logout")
def auth_logout(response: Response) -> dict[str, bool]:
    """Clear the dashboard session cookie."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}
