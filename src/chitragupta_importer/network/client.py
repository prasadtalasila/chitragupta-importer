"""A paced, retrying, caching client for the OpenAlex works API."""

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import quote, urlencode

from chitragupta_importer.network.cache import LIST_AGE, WORK_AGE, ResponseCache
from chitragupta_importer.network.transport import Response, Transport
from chitragupta_importer.network.works import SELECT, Work, short_id, work_from_json

MAX_RETRIES = 5
BATCH = 100
SEARCH_RESULTS = 10
REMAINING_HEADER = "x-ratelimit-remaining"


class OpenAlexFailed(Exception):
    """A request that could not be completed; the message never contains the key."""


class Clock(Protocol):
    """The time source the client needs."""

    def now(self) -> datetime:
        """The current time, timezone-aware."""

    def monotonic(self) -> float:
        """Seconds on a monotonic clock."""

    def sleep(self, seconds: float) -> None:
        """Block for `seconds`."""


class SystemClock:
    """The real clock."""

    def now(self) -> datetime:
        """The current time, timezone-aware UTC."""
        return datetime.now(UTC)

    def monotonic(self) -> float:
        """Seconds on a monotonic clock."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        """Block for `seconds`."""
        time.sleep(seconds)


@dataclass
class Counts:
    """Network requests by kind, cache hits, and the last reported daily budget."""

    single: int = 0
    list: int = 0
    search: int = 0
    cache_hits: int = 0
    remaining: str | None = None


def _header(response: Response, name: str) -> str | None:
    for key, value in response.headers.items():
        if key.lower() == name:
            return value
    return None


def _retry_after(response: Response) -> float | None:
    try:
        return float(_header(response, "retry-after") or "")
    except ValueError:
        return None


class OpenAlexClient:  # pylint: disable=too-many-instance-attributes
    """Fetches works from OpenAlex, at most one network request per `interval` seconds."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        api_key: str,
        cache: ResponseCache,
        transport: Transport,
        clock: Clock,
        *,
        interval: float = 1.0,
        refresh: bool = False,
        mailto: str | None = None,
        base: str = "https://api.openalex.org",
    ) -> None:
        self._api_key = api_key
        self._cache = cache
        self.transport = transport
        self._clock = clock
        self._interval = interval
        self._refresh = refresh
        self._mailto = mailto
        self._base = base
        self._last_request: float | None = None
        self.counts = Counts()

    def work(self, ref: str) -> Work | None:
        """The work for `W…`, `doi:…` or `arxiv:…`; None when OpenAlex has no such work."""
        path = f"/works/{quote(ref, safe=':/()')}?select={SELECT}"
        response = self._get(path, "single", WORK_AGE, missing_ok=True)
        return work_from_json(json.loads(response.body)) if response.status == 200 else None

    def works_by_ids(self, ids: Sequence[str]) -> list[Work]:
        """The works with the given OpenAlex IDs, fetched 100 per request."""
        works: list[Work] = []
        for start in range(0, len(ids), BATCH):
            batch = "|".join(ids[start : start + BATCH])
            path = f"/works?filter=ids.openalex:{batch}&per_page={BATCH}&select={SELECT}"
            works += [work_from_json(item) for item in self._results(path, "list", WORK_AGE)]
        return works

    def citing(self, work_id: str, limit: int) -> list[str]:
        """IDs of up to `limit` works citing `work_id`, most cited first."""
        size = min(limit, BATCH)
        ids: list[str] = []
        page = 1
        while len(ids) < limit:
            path = (
                f"/works?filter=cites:{work_id}&sort=cited_by_count:desc"
                f"&per_page={size}&page={page}&select=id"
            )
            found = [short_id(item["id"]) for item in self._results(path, "list", LIST_AGE)]
            ids += found
            if len(found) < size:
                break
            page += 1
        return ids[:limit]

    def search_title(self, title: str) -> list[Work]:
        """Up to ten works whose title matches `title`."""
        # Commas, pipes and colons are filter syntax and a quoted phrase cannot escape
        # them, so they are dropped from the title, as are quotes.
        plain = "".join(c for c in title if c not in ',|:"')
        phrase = quote(f'"{plain}"')
        path = f"/works?filter=title.search:{phrase}&per_page={SEARCH_RESULTS}&select={SELECT}"
        return [work_from_json(item) for item in self._results(path, "search", LIST_AGE)]

    def _results(self, path: str, kind: str, age: timedelta) -> list[dict[str, Any]]:
        return json.loads(self._get(path, kind, age).body)["results"]

    def _get(self, path: str, kind: str, age: timedelta, *, missing_ok: bool = False) -> Response:
        key = self._base + path
        cached = None if self._refresh else self._cache.get(key, age)
        if cached is not None:
            self.counts.cache_hits += 1
            response = Response(cached[0], {}, cached[1])
        else:
            response = self._fetch(key, kind)
            self._cache.put(key, response.status, response.body)
        if response.status == 404 and not missing_ok:
            raise OpenAlexFailed(f"{key}: HTTP 404")
        return response

    def _fetch(self, key: str, kind: str) -> Response:
        failure = ""
        for attempt in range(MAX_RETRIES + 1):
            wait = None
            try:
                response = self._send(key, kind)
            except OSError as error:
                failure = type(error).__name__
            else:
                if response.status in (200, 404):
                    return response
                failure = f"HTTP {response.status}"
                if response.status != 429 and response.status < 500:
                    raise OpenAlexFailed(f"{key}: {failure}")
                wait = _retry_after(response)
            if attempt < MAX_RETRIES:
                self._clock.sleep(2 * 2**attempt if wait is None else wait)
        raise OpenAlexFailed(f"{key}: {failure} after {MAX_RETRIES} retries")

    def _send(self, key: str, kind: str) -> Response:
        if self._last_request is not None:
            pause = self._interval - (self._clock.monotonic() - self._last_request)
            if pause > 0:
                self._clock.sleep(pause)
        self._last_request = self._clock.monotonic()
        setattr(self.counts, kind, getattr(self.counts, kind) + 1)
        extra = {"api_key": self._api_key} | ({"mailto": self._mailto} if self._mailto else {})
        response = self.transport(f"{key}{'&' if '?' in key else '?'}{urlencode(extra)}")
        self.counts.remaining = _header(response, REMAINING_HEADER) or self.counts.remaining
        return response
