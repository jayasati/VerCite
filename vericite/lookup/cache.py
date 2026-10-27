"""Local cache of successful Semantic Scholar answers (D-056), SQLite from the standard library.

File: <data_dir>/cache/papers.sqlite (git-ignored). One row per lookup key:
  "doi:<lower-case doi>"            a paper fetched by DOI
  "title:<normalised title>"        the candidate list of a title search
Only successful answers that found something are stored — never failures, never "not found"
(a DOI 404 or a title search with no candidates, so a newly indexed paper is found next time), never request
headers or API keys, and never report text. Entries older than MAX_AGE_DAYS are ignored and
fetched again. Clear with `python -m vericite clear-cache`.
"""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

MAX_AGE_DAYS = 30


def cache_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "papers.sqlite"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class PaperCache:
    def __init__(self, path: Path, clock=now_utc):
        self.path = path
        self.clock = clock
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS lookups (key TEXT PRIMARY KEY, provider TEXT NOT NULL, "
                       "response_json TEXT NOT NULL, retrieved_at TEXT NOT NULL)")

    @contextmanager
    def _connect(self):
        """Commit and always close: an open connection keeps the file locked on Windows."""
        with closing(sqlite3.connect(self.path)) as db, db:
            yield db

    def get(self, key: str) -> tuple[dict, str] | None:
        """(response, retrieved_at ISO time) if cached and not expired."""
        with self._connect() as db:
            row = db.execute("SELECT response_json, retrieved_at FROM lookups WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        if self.clock() - datetime.fromisoformat(row[1]) > timedelta(days=MAX_AGE_DAYS):
            return None
        return json.loads(row[0]), row[1]

    def put(self, key: str, provider: str, response: dict) -> str:
        retrieved_at = self.clock().isoformat(timespec="seconds")
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO lookups VALUES (?, ?, ?, ?)",
                       (key, provider, json.dumps(response, ensure_ascii=False), retrieved_at))
        return retrieved_at

    def count(self) -> int:
        with self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM lookups").fetchone()[0]


def clear_cache(data_dir: Path) -> bool:
    """Delete the cache file. Returns True if a file was deleted."""
    path = cache_path(data_dir)
    if path.exists():
        path.unlink()
        return True
    return False
