"""Local disk cache for raw API responses, keyed by a caller-supplied slug.

Keeps ingestion idempotent and avoids re-hitting sources (especially bolldata.se,
which asks for a 100s crawl-delay) when re-running a backfill after an interruption.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

_SLUG_SAFE = re.compile(r"[^a-zA-Z0-9_.-]+")


def slugify(*parts: str) -> str:
    return "__".join(_SLUG_SAFE.sub("-", p) for p in parts)


class RawCache:
    def __init__(self, root: Path, source: str):
        self.dir = root / source
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, slug: str) -> Path:
        return self.dir / f"{slug}.json"

    def read(self, slug: str, max_age_seconds: float | None) -> Any | None:
        path = self._path(slug)
        if not path.exists():
            return None
        if max_age_seconds is not None:
            age = time.time() - path.stat().st_mtime
            if age > max_age_seconds:
                return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def write(self, slug: str, data: Any) -> None:
        path = self._path(slug)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
