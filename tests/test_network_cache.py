"""Tests for the OpenAlex response cache."""

import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from chitragupta_importer.network.cache import LIST_AGE, WORK_AGE, ResponseCache

KEY = "https://api.openalex.org/works/W1"
DAY = timedelta(days=1)


class Clock:
    """A settable clock."""

    def __init__(self) -> None:
        self.moment = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.moment


def test_round_trip(tmp_path):
    cache = ResponseCache(tmp_path / "cache", Clock())
    cache.put(KEY, 200, '{"id": "é"}'.encode())
    assert cache.get(KEY, WORK_AGE) == (200, '{"id": "é"}'.encode())


def test_unknown_key_is_none(tmp_path):
    assert ResponseCache(tmp_path, Clock()).get(KEY, WORK_AGE) is None


def test_stale_entry_is_none(tmp_path):
    clock = Clock()
    cache = ResponseCache(tmp_path, clock)
    cache.put(KEY, 200, b"{}")
    clock.moment += LIST_AGE - DAY
    assert cache.get(KEY, LIST_AGE) == (200, b"{}")
    clock.moment += 2 * DAY
    assert cache.get(KEY, LIST_AGE) is None
    assert cache.get(KEY, WORK_AGE) == (200, b"{}")


def test_file_named_by_hash_of_key(tmp_path):
    ResponseCache(tmp_path, Clock()).put(KEY, 404, b"{}")
    name = hashlib.sha256(KEY.encode()).hexdigest() + ".json"
    assert [path.name for path in tmp_path.iterdir()] == [name]


@pytest.mark.parametrize(
    "content",
    ["not json", "[1]", '{"fetched": "x"}', '{"fetched": "bad", "status": 200, "body": ""}'],
)
def test_corrupt_entry_is_none(tmp_path, content):
    cache = ResponseCache(tmp_path, Clock())
    name = hashlib.sha256(KEY.encode()).hexdigest() + ".json"
    (tmp_path / name).write_text(content, encoding="utf-8")
    assert cache.get(KEY, WORK_AGE) is None
