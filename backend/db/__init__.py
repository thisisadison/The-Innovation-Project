"""Database connection and schema initialization."""

from backend.db.database import DEFAULT_DB_PATH, get_connection, init_db

__all__ = ["DEFAULT_DB_PATH", "get_connection", "init_db"]
