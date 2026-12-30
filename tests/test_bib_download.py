"""The PDF downloader: hosts, redirects, pacing, limits and all-or-nothing writes."""

import http.client
import io
import urllib.error
from email.message import Message
from hashlib import sha256

import pytest
from download_fixture import PDF, FakeBody, downloader, is_closed, reply
from network_fixture import FakeClock

from chitragupta_importer.sources.bib import download
from chitragupta_importer.sources.bib.download import DownloadFailed, Site, check_url, urllib_open

HOSTS = frozenset({"arxiv.org", "export.arxiv.org"})
SITE = Site(HOSTS, max_redirects=3)
URL = "https://export.arxiv.org/pdf/1"


@pytest.mark.parametrize("url", ["https://arxiv.org/pdf/1", "https://ARXIV.org:443/pdf/1"])
def test_permitted_urls(url):
    check_url(url, HOSTS)


@pytest.mark.parametrize(
    "url",
    [
        "http://arxiv.org/pdf/1",
        "file:///etc/passwd",
        "ftp://arxiv.org/1",
        "https://evil-arxiv.org/1",
        "https://arxiv.org.evil.com/1",
        "https://www.arxiv.org/1",
        "https://arxiv.org./1",
        "https://arxiv.org:8443/1",
        "https://arxiv.org:x/1",
        "https://arxiv.org@evil.com/1",
        "https://user@arxiv.org/1",
        "https://:pw@arxiv.org/1",
        "https://127.0.0.1/1",
        "https://[::1/1",
        "//evil.com/1",
        "",
    ],
)
def test_other_urls_rejected(url):
    with pytest.raises(DownloadFailed, match="rejected redirect"):
        check_url(url, HOSTS)


@pytest.mark.parametrize(
    "target", ["https://evil-arxiv.org/1", "http://arxiv.org/1", "file:///etc/passwd", ""]
)
def test_redirect_elsewhere_is_never_requested(target):
    first = reply(b"", 302, location=target)
    loader, opener = downloader({"pdf/1": first})
    with pytest.raises(DownloadFailed, match="rejected redirect"):
        loader.get(URL, SITE)
    assert all(url.startswith("https://export.arxiv.org/") for url in opener.urls)
    assert is_closed(first)


def test_redirect_within_the_site_is_followed():
    script = {"pdf/1": reply(b"", 301, location="https://arxiv.org/x"), "arxiv.org/x": reply()}
    loader, opener = downloader(script)
    assert loader.get(URL, SITE).status == 200
    assert opener.urls == [URL, "https://arxiv.org/x"]


def test_too_many_redirects_and_none_allowed():
    loader, opener = downloader({"pdf/1": lambda: reply(b"", 302, location="/pdf/1")})
    with pytest.raises(DownloadFailed, match="rejected redirect"):
        loader.get(URL, SITE)
    assert len(opener.calls) == 4
    with pytest.raises(DownloadFailed, match="rejected redirect"):
        loader.get(URL, Site(HOSTS))
    assert len(opener.calls) == 5


def test_requests_are_ten_seconds_apart():
    clock = FakeClock()
    loader, _ = downloader({"pdf": reply}, clock)
    loader.get(URL, SITE)
    loader.get(URL, SITE)
    clock.sleep(4)
    loader.get(URL, SITE)
    clock.sleep(11)
    loader.get(URL, SITE)
    assert clock.sleeps == [10.0, 4, 6.0, 11]


def test_short_wait_is_waited_out_and_long_one_is_returned():
    clock = FakeClock()
    script = [reply(b"", 429, retry_after="17"), reply(b"", 503), reply()]
    loader, _ = downloader({"pdf": script}, clock)
    assert loader.get(URL, SITE).status == 200
    assert clock.sleeps == [17.0, 10.0]
    loader, opener = downloader({"pdf": reply(b"", 429, retry_after="61")})
    assert loader.get(URL, SITE).status == 429 and len(opener.calls) == 1


@pytest.mark.parametrize("asked", ["0", "-5", "soon"])
def test_waiting_ends_after_five_retries(asked):
    loader, opener = downloader({"pdf": lambda: reply(b"", 429, retry_after=asked)})
    assert loader.get(URL, SITE).status == 429
    assert len(opener.calls) == 6


def test_network_error_names_only_its_type():
    site = Site(HOSTS, {"Authorization": "Bearer SECRET"})
    loader, _ = downloader({"pdf": ValueError("Invalid header value b'Bearer SECRET'")})
    with pytest.raises(DownloadFailed) as failed:
        loader.get(URL, site)
    assert str(failed.value) == "download failed (ValueError)"
    assert failed.value.__suppress_context__ and "SECRET" not in repr(site)


def test_save_writes_the_pdf_and_returns_its_hash(tmp_path):
    loader, _ = downloader({})
    answer = reply(content_length=str(len(PDF)))
    assert loader.save(answer, tmp_path / "files" / "k.pdf") == sha256(PDF).hexdigest()
    assert (tmp_path / "files" / "k.pdf").read_bytes() == PDF
    assert is_closed(answer)


class Dribble(FakeBody):
    """A body that gives one byte at a time."""

    def read(self, amount=-1, /):
        return super().read(1)


def test_pdf_header_split_over_chunks(tmp_path):
    loader, _ = downloader({})
    loader.save(reply(body=Dribble(PDF)), tmp_path / "k.pdf")
    assert (tmp_path / "k.pdf").read_bytes() == PDF


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (lambda: reply(b"<html>no</html>"), "not a PDF"),
        (lambda: reply(b"%PD"), "not a PDF"),
        (lambda: reply(b""), "not a PDF"),
        (lambda: reply(PDF + b"x" * 200), "too large"),
        (lambda: reply(content_length="999"), r"download failed \(incomplete\)"),
        (
            lambda: reply(body=FakeBody(error=http.client.IncompleteRead(b""))),
            r"download failed \(IncompleteRead\)",
        ),
        (lambda: reply(body=FakeBody(error=TimeoutError())), r"download failed \(TimeoutError\)"),
    ],
)
def test_bad_body_leaves_the_old_file(tmp_path, monkeypatch, answer, reason):
    monkeypatch.setattr(download, "MAX_BYTES", 100)
    dest = tmp_path / "k.pdf"
    dest.write_bytes(b"old")
    loader, _ = downloader({})
    made = answer()
    with pytest.raises(DownloadFailed, match=reason):
        loader.save(made, dest)
    assert [p.name for p in tmp_path.iterdir()] == ["k.pdf"] and dest.read_bytes() == b"old"
    assert is_closed(made)


def test_slow_body_is_given_up(tmp_path):
    clock = FakeClock()
    loader, _ = downloader({}, clock)
    body = FakeBody(PDF, on_read=lambda: clock.sleep(301))
    with pytest.raises(DownloadFailed, match="too slow"):
        loader.save(reply(body=body), tmp_path / "k.pdf")


def test_read_is_limited():
    loader, _ = downloader({})
    assert loader.read(reply(b"abc"), 3) == b"abc"
    with pytest.raises(DownloadFailed, match="too large"):
        loader.read(reply(b"abcd"), 3)


class _RealOpener:
    """Stands in for urllib's opener."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.request = None

    def open(self, request, timeout):
        assert timeout == 30
        self.request = request
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _message(**headers):
    message = Message()
    for name, value in headers.items():
        message[name] = value
    return message


def test_urllib_open_returns_error_statuses_as_replies(monkeypatch):
    error = urllib.error.HTTPError(URL, 302, "Found", _message(Location="/x"), io.BytesIO(b"b"))
    fake = _RealOpener(error)
    handlers = []
    monkeypatch.setattr(
        download.urllib.request, "build_opener", lambda *given: handlers.extend(given) or fake
    )
    answer = urllib_open(URL, {"User-agent": "x"})
    assert (answer.status, answer.headers, answer.body.read(9)) == (302, {"location": "/x"}, b"b")
    assert fake.request.full_url == URL and fake.request.headers == {"User-agent": "x"}
    assert handlers[0]().redirect_request(None, None, 302, "", {}, "https://arxiv.org") is None
