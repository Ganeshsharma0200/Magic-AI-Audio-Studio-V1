#!/usr/bin/env python3
"""Package a clean distributable source ZIP excluding heavy downloaded weights, caches, and venvs."""

from __future__ import annotations

import zipfile
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
EXCLUDE_TOP = {
    "environments",
    "models",
    "model_cache",
    "repositories",
    "outputs",
    "voice_library",
    "datasets",
    "projects",
    "logs",
}
EXCLUDE_PARTS = {".git", ".vite", "node_modules", "__pycache__", ".pytest_cache", "dist", ".venv"}
EXCLUDE_SUFFIXES = {".db", ".db-shm", ".db-wal", ".sqlite", ".pyc", ".zip", ".7z", ".log"}


def build_source_zip(dest_zip: Path) -> Path:
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(STUDIO_ROOT.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(STUDIO_ROOT)
            if rel.parts[0] in EXCLUDE_TOP:
                continue
            if rel.as_posix() == "config/hardware_profile.json":
                continue
            if any(part in EXCLUDE_PARTS for part in rel.parts):
                continue
            if path.suffix.lower() in EXCLUDE_SUFFIXES:
                continue
            zf.write(path, arcname=f"Magic-AI-Audio-Studio/{rel.as_posix()}")
            count += 1
    print(f"[OK] Created clean source archive: {dest_zip} ({count} files)")
    return dest_zip


if __name__ == "__main__":
    out = STUDIO_ROOT.parent / "Magic-AI-Audio-Studio-v1.0-source.zip"
    build_source_zip(out)
