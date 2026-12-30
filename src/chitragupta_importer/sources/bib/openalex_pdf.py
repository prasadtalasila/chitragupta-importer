"""PDFs from OpenAlex's own copies, at `content.openalex.org`."""

import re
from pathlib import Path

from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.sources.bib.download import (
    Downloader,
    DownloadFailed,
    HostClosed,
    Reply,
    Site,
)

HOST = "content.openalex.org"
# US dollars per PDF; the free allowance is one dollar a day.
PRICE = 0.01
ALLOWANCE_SPENT = "OpenAlex allowance spent"
_WORK_ID = re.compile(r"W[0-9]+")


def _dollars(reply: Reply, name: str) -> float | None:
    try:
        return float(reply.headers[name])
    except (KeyError, ValueError):
        return None


def _allowance_spent(reply: Reply) -> bool:
    """Whether a last 429 is about money, not pace.

    `Downloader.get` waits out a short 429, so one that asks for a long wait
    is about the day's allowance. The headers say so too when they are there.
    """
    left = _dollars(reply, "x-ratelimit-remaining-usd")
    if left is None:
        return True
    return left + (_dollars(reply, "x-ratelimit-prepaid-remaining-usd") or 0) < PRICE


class OpenAlexPdfs:
    """Downloads OpenAlex's copy of a work; the API key goes to this host only."""

    def __init__(self, downloader: Downloader, api_key: str) -> None:
        self._downloader = downloader
        self._site = Site(frozenset({HOST}), {"Authorization": f"Bearer {api_key}"})

    def save(self, work_id: str, dest: Path) -> str:
        """Write the PDF of `work_id` to `dest`; return its SHA-256.

        Raises DownloadFailed for this PDF, HostClosed when the day's
        allowance is spent and ImportRefused when the key is rejected.
        """
        if not _WORK_ID.fullmatch(work_id):
            raise DownloadFailed("not an OpenAlex work ID")
        reply = self._downloader.get(f"https://{HOST}/works/{work_id}.pdf", self._site)
        if reply.status == 200:
            return self._downloader.save(reply, dest)
        reply.body.close()
        if reply.status in (401, 403):
            raise ImportRefused(
                f"OpenAlex refused the PDF of {work_id} (HTTP {reply.status}); check"
                " OPENALEX_API_KEY. PDFs downloaded so far are kept; rerun to resume."
            )
        if reply.status == 429 and _allowance_spent(reply):
            raise HostClosed(ALLOWANCE_SPENT)
        raise DownloadFailed(f"download failed (HTTP {reply.status})")
