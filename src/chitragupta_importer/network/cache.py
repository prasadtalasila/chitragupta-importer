"""A disk cache of OpenAlex responses, one JSON file per request."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from chitragupta_importer.write import atomic_write

WORK_AGE = timedelta(days=180)
LIST_AGE = timedelta(days=30)
MISSING_AGE = timedelta(days=7)


class ResponseCache:
    """Stores `(status, body)` per key, readable while younger than a given age."""

    def __init__(self, directory: Path, now: Callable[[], datetime]) -> None:
        self._directory = directory
        self._now = now

    def _path(self, key: str) -> Path:
        return self._directory / f"{hashlib.sha256(key.encode()).hexdigest()}.json"

    def get(self, key: str, max_age: timedelta) -> tuple[int, bytes] | None:
        """The stored response if fetched within `max_age`; None if absent, stale or unreadable."""
        try:
            entry = json.loads(self._path(key).read_text(encoding="utf-8"))
            fetched = datetime.fromisoformat(entry["fetched"])
            if self._now() - fetched > max_age:
                return None
            return int(entry["status"]), entry["body"].encode("utf-8")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def put(self, key: str, status: int, body: bytes) -> None:
        """Store a response, stamped with the current time."""
        entry = {
            "fetched": self._now().isoformat(),
            "status": status,
            "body": body.decode("utf-8"),
        }
        atomic_write(self._path(key), json.dumps(entry))
