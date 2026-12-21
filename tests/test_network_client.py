"""The OpenAlex client: caching, pacing, retries, paging and key handling."""

import http.client
import io
import urllib.error

import pytest
from network_fixture import FakeClock, FakeTransport, json_response, make_client, work_json

from chitragupta_importer.network.client import OpenAlexFailed, SystemClock
from chitragupta_importer.network.transport import Response, urllib_transport


def page(*ids: str) -> Response:
    return json_response({"results": [{"id": f"https://openalex.org/{i}"} for i in ids]})


def test_work_parses_and_404_is_none(tmp_path):
    client = make_client(
        tmp_path / "cache",
        responses={"W1": json_response(work_json("W1")), "W2": Response(404, {}, b"{}")},
    )
    assert client.work("W1").id == "W1"
    assert client.work("W2") is None
    assert client.work("W2") is None
    assert client.counts.single == 2 and client.counts.cache_hits == 1


def test_work_url_forms_and_mailto(tmp_path):
    client = make_client(
        tmp_path / "cache", responses={"doi:": json_response(work_json("W1"))}, mailto="a@b.c"
    )
    client.work("doi:10.1/x y")
    url = client.transport.calls[0]
    assert "/works/doi:10.1/x%20y?select=id,doi" in url
    assert url.endswith("&api_key=KEY&mailto=a%40b.c")


def test_paces_network_requests(tmp_path):
    clock = FakeClock()
    client = make_client(
        tmp_path / "cache",
        clock=clock,
        responses={"W1": json_response(work_json("W1")), "W2": json_response(work_json("W2"))},
    )
    client.work("W1")
    client.work("W2")
    client.work("W1")
    assert clock.sleeps == [1.0]


def test_retries_429_with_retry_after(tmp_path):
    clock = FakeClock()
    ok = json_response(work_json("W1"))
    client = make_client(
        tmp_path / "cache",
        clock=clock,
        responses={"W1": [Response(429, {"retry-after": "7"}, b""), ok]},
    )
    assert client.work("W1").id == "W1"
    assert clock.sleeps == [7]


def test_unparsable_retry_after_falls_back_to_backoff(tmp_path):
    clock = FakeClock()
    bad = Response(429, {"Retry-After": "Wed, 21 Oct 2026"}, b"")
    client = make_client(
        tmp_path / "cache", clock=clock, responses={"W1": [bad, json_response(work_json("W1"))]}
    )
    client.work("W1")
    assert clock.sleeps == [2]


def test_backoff_on_503_then_gives_up(tmp_path):
    clock = FakeClock()
    client = make_client(tmp_path / "cache", clock=clock, responses={"W1": Response(503, {}, b"")})
    with pytest.raises(OpenAlexFailed, match="HTTP 503"):
        client.work("W1")
    assert clock.sleeps == [2, 4, 8, 16, 32]
    assert client.counts.single == 6


def test_connection_error_is_retried(tmp_path):
    clock = FakeClock()
    script = [ConnectionResetError("x"), json_response(work_json("W1"))]
    client = make_client(tmp_path / "cache", clock=clock, responses={"W1": script})
    assert client.work("W1").id == "W1"
    assert clock.sleeps == [2]


def test_connection_error_names_the_class_when_giving_up(tmp_path):
    client = make_client(tmp_path / "cache", responses={"W1": [TimeoutError()] * 6})
    with pytest.raises(OpenAlexFailed, match="TimeoutError"):
        client.work("W1")


def test_400_fails_at_once(tmp_path):
    clock = FakeClock()
    client = make_client(tmp_path / "cache", clock=clock, responses={"W1": Response(400, {}, b"")})
    with pytest.raises(OpenAlexFailed, match="HTTP 400"):
        client.work("W1")
    assert clock.sleeps == []
    assert client.counts.single == 1


def test_failures_are_not_cached(tmp_path):
    client = make_client(tmp_path / "cache", responses={"W1": Response(400, {}, b"")})
    with pytest.raises(OpenAlexFailed):
        client.work("W1")
    assert not list((tmp_path / "cache").iterdir())


def test_list_404_fails(tmp_path):
    client = make_client(tmp_path / "cache", responses={"filter=": Response(404, {}, b"")})
    with pytest.raises(OpenAlexFailed, match="HTTP 404"):
        client.citing("W1", 5)


def test_refresh_ignores_cache(tmp_path):
    responses = {"W1": json_response(work_json("W1"))}
    make_client(tmp_path / "cache", responses=responses).work("W1")
    cached = make_client(tmp_path / "cache", responses=responses)
    cached.work("W1")
    assert cached.transport.calls == []
    fresh = make_client(tmp_path / "cache", responses=responses, refresh=True)
    fresh.work("W1")
    assert len(fresh.transport.calls) == 1


def test_remaining_budget_is_kept(tmp_path):
    reply = Response(404, {"X-RateLimit-Remaining": "123", "Other": "x"}, b"{}")
    client = make_client(tmp_path / "cache", responses={"W1": reply})
    assert client.counts.remaining is None
    client.work("W1")
    assert client.counts.remaining == "123"


def test_citing_pages_until_limit(tmp_path):
    first = [f"W{n}" for n in range(100)]
    client = make_client(
        tmp_path / "cache",
        responses={"&page=1&": page(*first), "&page=2&": page("W100", "W101")},
    )
    assert client.citing("W9", 150) == first + ["W100", "W101"]
    assert client.counts.list == 2
    assert "per_page=100" in client.transport.calls[0]
    assert "filter=cites:W9&sort=cited_by_count:desc" in client.transport.calls[0]


def test_citing_stops_at_limit_and_uses_small_pages(tmp_path):
    client = make_client(tmp_path / "cache", responses={"&page=1&": page("W1", "W2")})
    assert client.citing("W9", 2) == ["W1", "W2"]
    assert "per_page=2" in client.transport.calls[0]
    assert len(client.transport.calls) == 1


def test_works_by_ids_batches_by_100(tmp_path):
    ids = [f"W{n}" for n in range(150)]
    results = json_response({"results": [work_json("W0")]})
    client = make_client(tmp_path / "cache", responses={"filter=ids.openalex:": results})
    assert len(client.works_by_ids(ids)) == 2
    assert len(client.transport.calls) == 2
    assert "W99&per_page=100" in client.transport.calls[0]
    assert "ids.openalex:W100|" in client.transport.calls[1]
    assert client.works_by_ids([]) == []


def test_search_title_strips_filter_syntax_and_encodes(tmp_path):
    results = json_response({"results": [work_json("W1")]})
    client = make_client(tmp_path / "cache", responses={"title.search": results})
    assert client.search_title('A, "b": c|d')[0].id == "W1"
    assert "title.search:%22A%20b%20cd%22&per_page=10" in client.transport.calls[0]
    assert client.counts.search == 1


def test_key_never_stored_or_reported(tmp_path):
    client = make_client(tmp_path / "cache", key="SECRET", responses={"W1": Response(503, {}, b"")})
    with pytest.raises(OpenAlexFailed) as failure:
        client.work("W1")
    assert "SECRET" not in str(failure.value)
    page_w2 = json_response(work_json("W2"))
    ok = make_client(tmp_path / "cache", key="SECRET", responses={"W2": page_w2})
    ok.work("W2")
    for path in (tmp_path / "cache").iterdir():
        assert "SECRET" not in path.name and "SECRET" not in path.read_text()
    assert all("api_key=SECRET" in url for url in ok.transport.calls)


def test_system_clock_and_fake_transport_guard():
    clock = SystemClock()
    assert clock.now().tzinfo is not None
    assert clock.monotonic() <= clock.monotonic()
    clock.sleep(0)
    with pytest.raises(AssertionError, match="unscripted"):
        FakeTransport({})("http://x")


def test_urllib_transport_turns_http_errors_into_responses(monkeypatch):
    def refuse(url, timeout):
        raise urllib.error.HTTPError(url, 429, "slow", {"Retry-After": "3"}, io.BytesIO(b"no"))

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    response = urllib_transport("http://x")
    assert (response.status, response.headers["Retry-After"], response.body) == (429, "3", b"no")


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
