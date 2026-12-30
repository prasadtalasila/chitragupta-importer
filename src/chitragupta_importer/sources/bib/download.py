"""Downloading a PDF over HTTPS from named hosts only, slowly and within limits."""

import http.client
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin, urlsplit

from chitragupta_importer.network.client import Clock
from chitragupta_importer.write import replace_via_temp

REQUEST_INTERVAL = 10.0
MAX_BYTES = 100 * 1024 * 1024
MAX_SECONDS = 300
MAX_WAIT = 60
RETRIES = 5
CHUNK = 1 << 16
_SOCKET_TIMEOUT = 30
_REDIRECTS = (301, 302, 303, 307, 308)
_NETWORK_ERRORS = (OSError, http.client.HTTPException, ValueError)


class DownloadFailed(Exception):
    """One PDF that could not be had; the message is the reason and holds no key."""


class HostClosed(Exception):
    """A host that will serve no more PDFs in this run; the message says why."""


class Body(Protocol):
    """What a reply's body must offer."""

    def read(self, amount: int, /) -> bytes:
        """Up to `amount` bytes; empty at the end."""

    def close(self) -> None:
        """Release the connection."""


@dataclass(frozen=True)
class Reply:
    """An HTTP reply whose body is not read yet; header names are in lower case."""

    status: int
    headers: Mapping[str, str]
    body: Body


Opener = Callable[[str, Mapping[str, str]], Reply]
Keep = Callable[[bytes], object]
Feed = Callable[[Keep], None]


def check_pdf(feed: Feed, keep: Keep) -> str:
    """Pass each chunk that `feed` gives on to `keep`; return the SHA-256 of the whole.

    DownloadFailed as soon as the chunks turn out not to be a PDF.
    """
    digest = sha256()
    start = b""

    def checked(chunk: bytes) -> None:
        nonlocal start
        if len(start) < 5:
            start = (start + chunk)[:5]
            if not b"%PDF-".startswith(start):
                raise DownloadFailed("not a PDF")
        digest.update(chunk)
        keep(chunk)

    feed(checked)
    if len(start) < 5:
        raise DownloadFailed("not a PDF")
    return digest.hexdigest()


def save_pdf(feed: Feed, dest: Path) -> str:
    """Write the PDF that `feed` gives to `dest`, all or nothing; return its SHA-256."""
    digests: list[str] = []
    replace_via_temp(dest, lambda handle: digests.append(check_pdf(feed, handle.write)))
    return digests[0]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Hands a redirect back instead of following it, so that its target can be checked."""

    def redirect_request(self, *_args, **_kwargs):  # pylint: disable=signature-differs
        """Never follow."""
        return None


def urllib_open(url: str, headers: Mapping[str, str]) -> Reply:
    """GET `url` without following a redirect; an HTTP error status is a Reply too."""
    request = urllib.request.Request(url, headers=dict(headers))
    try:
        reply = urllib.request.build_opener(_NoRedirect).open(request, timeout=_SOCKET_TIMEOUT)
    except urllib.error.HTTPError as error:
        reply = error
    return Reply(reply.status, {k.lower(): v for k, v in reply.headers.items()}, reply)


@dataclass(frozen=True)
class Site:
    """The hosts one source may use, the headers they get and how many redirects to follow."""

    hosts: frozenset[str]
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)
    max_redirects: int = 0


def check_url(url: str, hosts: frozenset[str]) -> None:
    """DownloadFailed unless `url` is plain HTTPS on port 443 of exactly one of `hosts`."""
    try:
        parts = urlsplit(url)
        plain = parts.port in (None, 443) and parts.username is None and parts.password is None
    except ValueError:
        plain = False
    if not plain or parts.scheme != "https" or parts.hostname not in hosts:
        raise DownloadFailed("rejected redirect")


def _wait_asked(reply: Reply) -> float | None:
    """The seconds a `Retry-After` header asks for; None when absent or not a number."""
    try:
        wait = float(reply.headers.get("retry-after", ""))
    except ValueError:
        return None
    return wait if wait >= 0 else None


class Downloader:
    """One request at a time, REQUEST_INTERVAL seconds apart, whatever the host."""

    def __init__(self, opener: Opener, clock: Clock) -> None:
        self._open = opener
        self._clock = clock
        self._last: float | None = None

    def _request(self, url: str, site: Site) -> Reply:
        check_url(url, site.hosts)
        if self._last is not None:
            pause = REQUEST_INTERVAL - (self._clock.monotonic() - self._last)
            if pause > 0:
                self._clock.sleep(pause)
        try:
            return self._open(url, {"User-Agent": "chitragupta-importer", **site.headers})
        except _NETWORK_ERRORS as error:
            raise DownloadFailed(f"download failed ({type(error).__name__})") from None
        finally:
            self._last = self._clock.monotonic()

    def _follow(self, url: str, site: Site) -> Reply:
        """The reply once redirects, each to a permitted URL, are followed."""
        reply = self._request(url, site)
        for _ in range(site.max_redirects):
            if reply.status not in _REDIRECTS:
                return reply
            reply.body.close()
            url = urljoin(url, reply.headers.get("location", ""))
            reply = self._request(url, site)
        if reply.status in _REDIRECTS:
            reply.body.close()
            raise DownloadFailed("rejected redirect")
        return reply

    def get(self, url: str, site: Site) -> Reply:
        """The reply to a GET, waiting out a 429 or 503 that asks for at most MAX_WAIT seconds."""
        for _ in range(RETRIES):
            reply = self._follow(url, site)
            if reply.status not in (429, 503):
                return reply
            wait = _wait_asked(reply)
            if wait is not None and wait > MAX_WAIT:
                return reply
            reply.body.close()
            self._clock.sleep(REQUEST_INTERVAL if wait is None else wait)
        return self._follow(url, site)

    def read(self, reply: Reply, limit: int) -> bytes:
        """The whole body of a small reply; DownloadFailed when it is over `limit` bytes."""
        chunks: list[bytes] = []
        self._copy(reply, lambda chunk: chunks.append(chunk), limit)  # pylint: disable=unnecessary-lambda
        return b"".join(chunks)

    def save(self, reply: Reply, dest: Path) -> str:
        """Write the reply's PDF to `dest`, all or nothing; return its SHA-256."""
        return save_pdf(lambda keep: self._copy(reply, keep, MAX_BYTES), dest)

    def _copy(self, reply: Reply, keep: Keep, limit: int) -> None:
        """Pass the body to `keep` in chunks, within the size and time limits, and close it."""
        started = self._clock.monotonic()
        size = 0
        try:
            while chunk := self._chunk(reply):
                size += len(chunk)
                if size > limit:
                    raise DownloadFailed("too large")
                if self._clock.monotonic() - started > MAX_SECONDS:
                    raise DownloadFailed("too slow")
                keep(chunk)
        finally:
            reply.body.close()
        if reply.headers.get("content-length", str(size)) != str(size):
            raise DownloadFailed("download failed (incomplete)")

    @staticmethod
    def _chunk(reply: Reply) -> bytes:
        try:
            return reply.body.read(CHUNK)
        except _NETWORK_ERRORS as error:
            raise DownloadFailed(f"download failed ({type(error).__name__})") from None
