"""Shared FastAPI dependencies."""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends

from backend.config import Settings, get_settings


def get_db_path(settings: Settings = Depends(get_settings)) -> Path:
    return settings.db_path
