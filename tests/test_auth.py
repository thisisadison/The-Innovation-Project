"""Tests for optional two-role (Viewer + Admin) signed-cookie authentication."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.config import get_settings
from backend.db.database import init_db
from backend.main import create_app
from backend.services import auth as auth_svc


def _make_auth_client(tmp_path: Path, monkeypatch, *, view_pw: str | None = "viewer-pass", admin_pw: str | None = "admin-pass") -> TestClient:
    db_path = tmp_path / "auth_test.db"
    init_db(db_path)
    test_settings = replace(
        get_settings(),
        data_dir=tmp_path,
        db_path=db_path,
        dashboard_view_password=view_pw,
        dashboard_admin_password=admin_pw,
        dashboard_auth_secret=None,
    )
    monkeypatch.setattr(auth_svc, "get_settings", lambda: test_settings)
    monkeypatch.setattr("backend.api.routers.auth.get_settings", lambda: test_settings)
    auth_svc.reset_rate_limiter()

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app)


def test_auth_disabled_when_no_passwords_configured(tmp_path: Path, monkeypatch) -> None:
    client = _make_auth_client(tmp_path, monkeypatch, view_pw=None, admin_pw=None)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {"auth_enabled": False, "authenticated": True, "role": "admin"}
    assert client.get("/api/dashboard/overview").status_code == 200


def test_unauthenticated_blocked_and_public_routes_open(tmp_path: Path, monkeypatch) -> None:
    client = _make_auth_client(tmp_path, monkeypatch)
    assert client.get("/api/health").status_code == 200
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {"auth_enabled": True, "authenticated": False, "role": None}
    assert client.get("/api/dashboard/overview").status_code == 401
    assert client.get("/api/ai-detection/analyses").status_code == 401
    assert client.get("/api/ethics/checks").status_code == 401
    assert client.post("/api/citations/sync").status_code == 401


def test_viewer_read_only_and_confidential_routes_enforced(tmp_path: Path, monkeypatch) -> None:
    client = _make_auth_client(tmp_path, monkeypatch)

    # Wrong password rejected
    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401

    # Viewer login
    login = client.post("/api/auth/login", json={"password": "viewer-pass"})
    assert login.status_code == 200
    assert login.json() == {"auth_enabled": True, "authenticated": True, "role": "viewer"}
    assert auth_svc.SESSION_COOKIE_NAME in login.cookies

    me = client.get("/api/auth/me")
    assert me.json()["role"] == "viewer"

    # Read endpoints + AI Detection allowed for Viewers (local weights, free)
    assert client.get("/api/dashboard/overview").status_code == 200
    assert client.get("/api/citations/status").status_code == 200
    assert client.get("/api/cns/status").status_code == 200
    assert client.get("/api/ai-detection/analyses").status_code == 200
    ai_post = client.post("/api/ai-detection/analyses/text", json={"text": "too short"})
    assert ai_post.status_code not in (401, 403)

    # Translation POST allowed for Viewer language toggle
    with patch("backend.api.routers.i18n.get_i18n_status", return_value={}):
        tr_resp = client.post("/api/i18n/translate", json={"texts": []})
    assert tr_resp.status_code not in (401, 403)

    # Mutating & Ethics Check routes return 403 for Viewer
    assert client.post("/api/citations/sync").status_code == 403
    assert client.post("/api/cns/sync").status_code == 403
    assert client.post("/api/promotion/sync").status_code == 403
    assert client.post("/api/dashboard/import").status_code == 403
    assert client.post("/api/dashboard/publications", json={}).status_code == 403
    assert client.post("/api/x-analytics/upload").status_code == 403
    assert client.get("/api/ethics/checks").status_code == 403
    assert client.get("/api/cns/topic-authors?topic_id=T1&refresh=true").status_code == 403

    # Logout clears cookie
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/dashboard/overview").status_code == 401


def test_admin_has_full_access(tmp_path: Path, monkeypatch) -> None:
    client = _make_auth_client(tmp_path, monkeypatch)
    login = client.post("/api/auth/login", json={"password": "admin-pass"})
    assert login.status_code == 200
    assert login.json()["role"] == "admin"

    assert client.get("/api/ai-detection/analyses").status_code == 200
    assert client.get("/api/ethics/checks").status_code == 200
    assert client.get("/api/dashboard/overview").status_code == 200


def test_tampered_or_expired_token_rejected(tmp_path: Path, monkeypatch) -> None:
    client = _make_auth_client(tmp_path, monkeypatch)
    settings = replace(
        get_settings(),
        dashboard_view_password="viewer-pass",
        dashboard_admin_password="admin-pass",
    )
    # Tampered signature
    valid = auth_svc.create_session_token("admin", settings)
    tampered = valid[:-1] + ("0" if valid[-1] != "0" else "1")
    client.cookies.set(auth_svc.SESSION_COOKIE_NAME, tampered)
    assert client.get("/api/dashboard/overview").status_code == 401

    # Expired token
    expired = auth_svc.create_session_token("admin", settings, now=1_000_000)
    assert auth_svc.parse_session_token(expired, settings, now=1_000_000 + auth_svc.SESSION_TTL_SECONDS + 1) is None


def test_login_rate_limiter_blocks_after_10_failures(tmp_path: Path, monkeypatch) -> None:
    client = _make_auth_client(tmp_path, monkeypatch)
    for _ in range(auth_svc.MAX_LOGIN_FAILURES):
        resp = client.post("/api/auth/login", json={"password": "bad"})
        assert resp.status_code == 401
    blocked = client.post("/api/auth/login", json={"password": "bad"})
    assert blocked.status_code == 429
