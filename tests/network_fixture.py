"""Builders of OpenAlex JSON, and a fake transport and clock, for the network tests."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from chitragupta_importer.network.cache import ResponseCache
from chitragupta_importer.network.client import OpenAlexClient
from chitragupta_importer.network.transport import Response

Scripted = Response | list[Response | Exception]


def work_json(id: str, **overrides: Any) -> dict[str, Any]:  # pylint: disable=redefined-builtin
    """A full OpenAlex work with sensible defaults; `overrides` replace fields."""
    work: dict[str, Any] = {
        "id": f"https://openalex.org/{id}",
        "doi": f"https://doi.org/10.1/{id.lower()}",
        "title": "A title",
        "publication_year": 2020,
        "primary_location": {"source": {"display_name": "A Journal"}},
        "authorships": [
            {"author": {"display_name": "Ada"}},
            {"author": {"display_name": "Bob"}},
        ],
        "cited_by_count": 7,
        "fwci": 1.5,
        "counts_by_year": [
            {"year": 2021, "cited_by_count": 3},
            {"year": 2020, "cited_by_count": 4},
        ],
        "is_retracted": False,
        "type": "article",
        "primary_topic": {"subfield": {"display_name": "A Subfield"}},
        "open_access": {"oa_url": "https://example.org/a.pdf"},
        "referenced_works": [],
    }
    work.update(overrides)
    return work


class FakeTransport:
    """Answers each URL from the first scripted key it contains; records every call.

    A list value is consumed in order: a Response is returned, an exception raised.
    """

    def __init__(self, responses: Mapping[str, Scripted]) -> None:
        self._responses = dict(responses)
        self.calls: list[str] = []

    def __call__(self, url: str) -> Response:
        self.calls.append(url)
        for key, scripted in self._responses.items():
            if key in url:
                step = scripted.pop(0) if isinstance(scripted, list) else scripted
                if isinstance(step, Exception):
                    raise step
                return step
        raise AssertionError(f"unscripted URL: {url}")


class FakeClock:
    """A clock that only moves when told to sleep."""

    def __init__(self) -> None:
        self._start = datetime(2026, 1, 1, tzinfo=UTC)
        self._elapsed = 0.0
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        """The start time plus the time slept."""
        return self._start + timedelta(seconds=self._elapsed)

    def monotonic(self) -> float:
        """Seconds slept so far."""
        return self._elapsed

    def sleep(self, seconds: float) -> None:
        """Advance time and record the sleep."""
        self._elapsed += seconds
        self.sleeps.append(seconds)


def json_response(data: Any) -> Response:
    """A 200 response carrying `data` as JSON."""
    return Response(200, {}, json.dumps(data).encode("utf-8"))


def make_client(
    cache_dir: Path,
    *,
    key: str = "KEY",
    responses: Mapping[str, Scripted] | None = None,
    clock: FakeClock | None = None,
    **client_kwargs: Any,
) -> OpenAlexClient:
    """A client over a fake transport; its cache lives in `cache_dir / "cache"`."""
    clock = clock or FakeClock()
    cache_path = cache_dir / "cache"
    cache_path.mkdir(exist_ok=True)
    transport = FakeTransport(responses or {})
    return OpenAlexClient(
        key, ResponseCache(cache_path, clock.now), transport, clock, **client_kwargs
    )
