"""The OpenAlex client: hardening against bad responses and odd input."""

import http.client
from datetime import timedelta

import pytest
from network_fixture import FakeClock, json_response, make_client, work_json

from chitragupta_importer.network.client import OpenAlexFailed
from chitragupta_importer.network.transport import Response


def test_cached_404_is_refetched_after_seven_days(tmp_path):
    clock = FakeClock()
    client = make_client(tmp_path, clock=clock, responses={"W2": Response(404, {}, b"{}")})
    assert client.work("W2") is None
    clock.sleep(timedelta(days=7).total_seconds())
    assert client.work("W2") is None
    assert len(client.transport.calls) == 1
    clock.sleep(1)
    assert client.work("W2") is None
    assert len(client.transport.calls) == 2


def test_cached_work_is_kept_past_seven_days(tmp_path):
    clock = FakeClock()
    client = make_client(tmp_path, clock=clock, responses={"W1": json_response(work_json("W1"))})
    client.work("W1")
    clock.sleep(timedelta(days=8).total_seconds())
    assert client.work("W1").id == "W1"
    assert len(client.transport.calls) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_key_is_named_but_not_shown(tmp_path, status):
    client = make_client(tmp_path, key="SECRET", responses={"W1": Response(status, {}, b"")})
    with pytest.raises(OpenAlexFailed, match=r"API key was rejected.*OPENALEX_API_KEY") as info:
        client.work("W1")
    assert "SECRET" not in str(info.value)


def test_incomplete_read_is_retried(tmp_path):
    clock = FakeClock()
    script = [http.client.IncompleteRead(b""), json_response(work_json("W1"))]
    client = make_client(tmp_path / "cache", clock=clock, responses={"W1": script})
    assert client.work("W1").id == "W1"
    assert clock.sleeps == [2]


def test_list_404_is_not_cached(tmp_path):
    client = make_client(tmp_path / "cache", responses={"filter=": Response(404, {}, b"{}")})
    with pytest.raises(OpenAlexFailed):
        client.citing("W1", 5)
    assert not list((tmp_path / "cache").iterdir())


@pytest.mark.parametrize("value", ["-3", "nan"])
def test_unusable_retry_after_uses_backoff(tmp_path, value):
    clock = FakeClock()
    bad = Response(429, {"Retry-After": value}, b"")
    script = [bad, json_response(work_json("W1"))]
    make_client(tmp_path / "cache", clock=clock, responses={"W1": script}).work("W1")
    assert clock.sleeps == [2]


def test_long_retry_after_fails_at_once(tmp_path):
    clock = FakeClock()
    slow = Response(429, {"Retry-After": "3600"}, b"")
    client = make_client(tmp_path / "cache", clock=clock, responses={"W1": slow})
    with pytest.raises(OpenAlexFailed, match="3600 seconds.*daily budget"):
        client.work("W1")
    assert not clock.sleeps


def test_unparsable_200_is_retried_and_never_cached(tmp_path):
    clock = FakeClock()
    garbage = Response(200, {}, b"<html>")
    client = make_client(tmp_path / "cache", clock=clock, responses={"W1": garbage})
    with pytest.raises(OpenAlexFailed, match="unparsable body"):
        client.work("W1")
    assert clock.sleeps == [2, 4, 8, 16, 32]
    assert not list((tmp_path / "cache").iterdir())


def test_ids_are_percent_encoded(tmp_path):
    results = json_response({"results": []})
    client = make_client(tmp_path / "cache", responses={"/works?": results})
    client.works_by_ids(["W1", "W 2\n"])
    client.citing("W 3\n", 5)
    assert "ids.openalex:W1|W%202%0A&" in client.transport.calls[0]
    assert "cites:W%203%0A&" in client.transport.calls[1]


def test_blank_title_makes_no_request(tmp_path):
    client = make_client(tmp_path / "cache")
    assert client.search_title(' , | : " ') == []
    assert client.transport.calls == []
