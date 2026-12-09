"""SQLite persistent cache and editorial overrides for dynamic NMT translations."""

from __future__ import annotations

import sqlite3
from typing import Any


def init_i18n_tables(conn: sqlite3.Connection) -> None:
    """Create persistent translation cache table (survives restarts; protects admin overrides)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS translation_cache (
            source_text TEXT NOT NULL,
            source_lang TEXT NOT NULL DEFAULT 'en',
            target_lang TEXT NOT NULL DEFAULT 'zh',
            translated_text TEXT NOT NULL,
            provider TEXT NOT NULL,
            is_override INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (source_text, source_lang, target_lang)
        );

        CREATE INDEX IF NOT EXISTS idx_translation_cache_lang
            ON translation_cache(source_lang, target_lang);
        """
    )


def get_cached_translations(
    conn: sqlite3.Connection,
    texts: list[str],
    *,
    source_lang: str = "en",
    target_lang: str = "zh",
) -> dict[str, str]:
    """Fetch already-cached translations for a batch of source strings."""
    unique = [t for t in dict.fromkeys(texts) if t]
    if not unique:
        return {}
    result: dict[str, str] = {}
    # Chunk to stay well under SQLite variable limits
    for i in range(0, len(unique), 400):
        chunk = unique[i : i + 400]
        placeholders = ",".join("?" for _ in chunk)
        rows = conn.execute(
            f"""
            SELECT source_text, translated_text
            FROM translation_cache
            WHERE source_lang = ? AND target_lang = ? AND source_text IN ({placeholders})
            """,
            [source_lang, target_lang, *chunk],
        ).fetchall()
        for r in rows:
            result[r["source_text"]] = r["translated_text"]
    return result


def upsert_translations(
    conn: sqlite3.Connection,
    mapping: dict[str, str],
    *,
    source_lang: str = "en",
    target_lang: str = "zh",
    provider: str,
    is_override: bool = False,
) -> int:
    """Store translations in SQLite; never overwrites pinned editorial overrides unless is_override=True."""
    if not mapping:
        return 0
    rows = [
        (src, source_lang, target_lang, dst, provider, 1 if is_override else 0)
        for src, dst in mapping.items()
        if src and dst
    ]
    if not rows:
        return 0

    if is_override:
        conn.executemany(
            """
            INSERT INTO translation_cache (
                source_text, source_lang, target_lang, translated_text, provider, is_override, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(source_text, source_lang, target_lang) DO UPDATE SET
                translated_text = excluded.translated_text,
                provider = excluded.provider,
                is_override = 1,
                updated_at = datetime('now')
            """,
            rows,
        )
    else:
        conn.executemany(
            """
            INSERT INTO translation_cache (
                source_text, source_lang, target_lang, translated_text, provider, is_override, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(source_text, source_lang, target_lang) DO UPDATE SET
                translated_text = excluded.translated_text,
                provider = excluded.provider,
                updated_at = datetime('now')
            WHERE translation_cache.is_override = 0
            """,
            rows,
        )
    return len(rows)


def get_translation_cache_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS cached_count,
            COALESCE(SUM(CASE WHEN is_override = 1 THEN 1 ELSE 0 END), 0) AS override_count,
            MAX(updated_at) AS last_updated_at
        FROM translation_cache
        """
    ).fetchone()
    by_provider = {
        r["provider"]: r["cnt"]
        for r in conn.execute(
            "SELECT provider, COUNT(*) AS cnt FROM translation_cache GROUP BY provider ORDER BY cnt DESC"
        ).fetchall()
    }
    return {
        "cached_count": row["cached_count"] if row else 0,
        "override_count": row["override_count"] if row else 0,
        "last_updated_at": row["last_updated_at"] if row else None,
        "by_provider": by_provider,
    }
