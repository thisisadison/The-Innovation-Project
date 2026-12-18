"""Where uploaded manuscripts are kept. Local folder today; swap for object storage when hosted."""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_upload(data: bytes, extension: str, storage_dir: Path) -> tuple[str, Path]:
    """Content-addressed save: identical uploads share one file. Returns (sha256, path)."""
    digest = sha256_bytes(data)
    folder = storage_dir / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}{extension.lower()}"
    if not path.exists():
        path.write_bytes(data)
    return digest, path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def delete_files(paths: list[str], storage_dir: Path) -> int:
    """Delete stored uploads (only inside ``storage_dir``). Returns how many were removed."""
    root = storage_dir.resolve()
    removed = 0
    for p in paths:
        path = Path(p).resolve()
        if root in path.parents and path.is_file():
            try:
                path.unlink()
            except OSError:  # e.g. still open by an analysis on Windows; the record is gone, the file is orphaned
                continue
            removed += 1
    return removed
