"""Copy promotion data between installs, so a second machine does not download it all again.

On the machine that has the data:
    python -m backend.services.promotion.transfer export promo-data.db
On the other machine (after pulling the code), with the file copied over:
    python -m backend.services.promotion.transfer import promo-data.db

Importing merges: rows the target lacks are added, and a row the target already has is replaced only when the
imported copy is newer. The next Refresh Promotion Data then only fetches what changed since the export.
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from backend.config import get_settings
from backend.db.database import get_connection
from backend.services.promotion.repository import init_promotion_tables

TABLES = ("promo_paper_dates", "promo_citing_works", "promo_crossref_dates", "promo_altmetric")

_PAPER_DATE_COLS = (
    "doi", "openalex_id", "online_date", "cited_by_count", "citing_fetched_count", "citing_synced_at", "synced_at"
)
_ALTMETRIC_COLS = (
    "doi", "status", "altmetric_id", "score", "counts_json", "readers_json", "details_url", "first_seen", "fetched_at"
)


def _counts(conn: sqlite3.Connection, schema: str) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {schema}.{t}").fetchone()[0] for t in TABLES}


def export_promo_data(db_path: Path | str, out_path: Path | str) -> dict[str, int]:
    out = Path(out_path)
    if out.exists():
        raise FileExistsError(f"{out} already exists; choose a new file name")
    conn = get_connection(db_path)
    try:
        init_promotion_tables(conn)
        conn.execute("ATTACH DATABASE ? AS dest", (str(out),))
        for t in TABLES:
            conn.execute(f"CREATE TABLE dest.{t} AS SELECT * FROM main.{t}")
        conn.commit()
        counts = _counts(conn, "dest")
        conn.execute("DETACH DATABASE dest")
    finally:
        conn.close()
    return counts


def _upsert_newer(conn: sqlite3.Connection, table: str, cols: tuple[str, ...], key: str, newer_col: str) -> None:
    names = ", ".join(cols)
    updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c != key)
    conn.execute(
        f"""
        INSERT INTO main.{table} ({names}) SELECT {names} FROM src.{table} WHERE true
        ON CONFLICT({key}) DO UPDATE SET {updates}
        WHERE COALESCE(excluded.{newer_col}, '') > COALESCE(main.{table}.{newer_col}, '')
        """
    )


def import_promo_data(db_path: Path | str, in_path: Path | str) -> dict[str, int]:
    """Merge an exported file into this install; returns how many rows each table gained."""
    src = Path(in_path)
    if not src.exists():
        raise FileNotFoundError(f"{src} not found")
    conn = get_connection(db_path)
    try:
        init_promotion_tables(conn)
        conn.commit()
        conn.execute("ATTACH DATABASE ? AS src", (str(src),))
        present = {r[0] for r in conn.execute("SELECT name FROM src.sqlite_master WHERE type = 'table'")}
        missing = [t for t in TABLES if t not in present]
        if missing:
            raise ValueError(f"{src} is not a promotion data export (missing {', '.join(missing)})")
        before = _counts(conn, "main")
        _upsert_newer(conn, "promo_paper_dates", _PAPER_DATE_COLS, "doi", "citing_synced_at")
        conn.execute(
            "INSERT OR IGNORE INTO main.promo_citing_works (cited_doi, citing_id, citing_date) "
            "SELECT cited_doi, citing_id, citing_date FROM src.promo_citing_works"
        )
        _upsert_newer(conn, "promo_crossref_dates", ("doi", "created_date", "fetched_at"), "doi", "fetched_at")
        _upsert_newer(conn, "promo_altmetric", _ALTMETRIC_COLS, "doi", "fetched_at")
        conn.commit()
        after = _counts(conn, "main")
        conn.execute("DETACH DATABASE src")
    finally:
        conn.close()
    return {t: after[t] - before[t] for t in TABLES}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Copy Promotional Effectiveness data between installs")
    parser.add_argument("action", choices=("export", "import"))
    parser.add_argument("file", help="the export file to write or read, e.g. promo-data.db")
    args = parser.parse_args(argv)
    db_path = get_settings().db_path
    if args.action == "export":
        counts = export_promo_data(db_path, args.file)
        print(f"Exported to {args.file}:")
    else:
        counts = import_promo_data(db_path, args.file)
        print(f"Imported into {db_path} (new rows per table):")
    for table, n in counts.items():
        print(f"  {table}: {n:,}")


if __name__ == "__main__":
    main()
