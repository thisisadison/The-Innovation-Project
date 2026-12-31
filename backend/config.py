"""Application configuration loaded from environment variables and `.env`."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _parse_csv(raw: str | None, default: list[str]) -> list[str]:
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_float(raw: str | None, default: float) -> float:
    if not raw or not raw.strip():
        return default
    try:
        val = float(raw.strip())
    except ValueError:
        return default
    return val if val >= 0 else default


@dataclass(frozen=True)
class Settings:
    app_name: str = "Innovation Dashboard API"
    project_root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    downloads_dir: Path = PROJECT_ROOT / "downloads"
    db_path: Path = field(
        default_factory=lambda: Path(os.getenv("DATABASE_PATH", str(PROJECT_ROOT / "data" / "innovation.db")))
    )
    unpaywall_email: str | None = field(default_factory=lambda: os.getenv("UNPAYWALL_EMAIL") or None)
    openalex_api_key: str | None = field(default_factory=lambda: os.getenv("OPENALEX_API_KEY") or None)
    core_api_key: str | None = field(default_factory=lambda: os.getenv("CORE_API_KEY") or None)
    # Promotional effectiveness sources (optional; each source is skipped until its credentials are set)
    altmetric_api_key: str | None = field(default_factory=lambda: (os.getenv("ALTMETRIC_API_KEY") or "").strip() or None)
    altmetric_api_secret: str | None = field(default_factory=lambda: (os.getenv("ALTMETRIC_API_SECRET") or "").strip() or None)
    auto_sync_daily: bool = field(
        default_factory=lambda: (os.getenv("AUTO_SYNC_DAILY") or "true").strip().lower() not in {"0", "false", "no"}
    )
    auto_sync_cns: bool = field(
        default_factory=lambda: (os.getenv("AUTO_SYNC_CNS") or "true").strip().lower() not in {"0", "false", "no"}
    )
    auto_sync_cns_interval_hours: float = field(
        default_factory=lambda: _parse_float(os.getenv("AUTO_SYNC_CNS_INTERVAL_HOURS"), 24.0)
    )
    auto_sync_promo: bool = field(
        default_factory=lambda: (os.getenv("AUTO_SYNC_PROMO") or "true").strip().lower() not in {"0", "false", "no"}
    )
    auto_sync_promo_interval_hours: float = field(
        default_factory=lambda: _parse_float(os.getenv("AUTO_SYNC_PROMO_INTERVAL_HOURS"), 24.0)
    )
    auto_sync_time: str = field(
        default_factory=lambda: (os.getenv("AUTO_SYNC_TIME") or "06:00").strip()
    )
    auto_sync_tz_offset_hours: float = field(
        default_factory=lambda: _parse_float(os.getenv("AUTO_SYNC_TZ_OFFSET_HOURS"), 8.0)
    )
    # Pluggable deterministic NMT translation settings (auto: azure -> deepl -> mymemory)
    translate_provider: str = field(default_factory=lambda: (os.getenv("TRANSLATE_PROVIDER") or "auto").strip().lower())
    azure_translator_key: str | None = field(default_factory=lambda: os.getenv("AZURE_TRANSLATOR_KEY") or None)
    azure_translator_region: str = field(
        default_factory=lambda: (os.getenv("AZURE_TRANSLATOR_REGION") or "global").strip()
    )
    azure_translator_endpoint: str = field(
        default_factory=lambda: (
            os.getenv("AZURE_TRANSLATOR_ENDPOINT") or "https://api.cognitive.microsofttranslator.com"
        ).rstrip("/")
    )
    deepl_api_key: str | None = field(default_factory=lambda: os.getenv("DEEPL_API_KEY") or None)
    translate_contact_email: str | None = field(
        default_factory=lambda: os.getenv("TRANSLATE_CONTACT_EMAIL") or os.getenv("UNPAYWALL_EMAIL") or None
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_csv(
            os.getenv("CORS_ORIGINS"),
            ["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
        )
    )
    # Optional two-role built-in login (Viewer + Admin). Leave both passwords blank to disable auth.
    dashboard_view_password: str | None = field(
        default_factory=lambda: (os.getenv("DASHBOARD_VIEW_PASSWORD") or "").strip() or None
    )
    dashboard_admin_password: str | None = field(
        default_factory=lambda: (os.getenv("DASHBOARD_ADMIN_PASSWORD") or "").strip() or None
    )
    dashboard_auth_secret: str | None = field(
        default_factory=lambda: (os.getenv("DASHBOARD_AUTH_SECRET") or "").strip() or None
    )

    @property
    def auth_enabled(self) -> bool:
        return bool(self.dashboard_view_password or self.dashboard_admin_password)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


DEFAULT_DB_PATH = get_settings().db_path
