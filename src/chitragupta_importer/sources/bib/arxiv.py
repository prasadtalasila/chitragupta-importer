"""PDFs from arXiv, and the titles that show an arXiv ID is the right paper."""

import re
from collections.abc import Iterable
from pathlib import Path
from xml.etree import ElementTree

from chitragupta_importer.identity import ARXIV_ID, arxiv_id
from chitragupta_importer.latex import title_key
from chitragupta_importer.sources.bib.download import (
    Downloader,
    DownloadFailed,
    HostClosed,
    Site,
)

# arXiv asks programs to use this host.
HOST = "export.arxiv.org"
REFUSED = "arXiv refused the request"
_SITE = Site(frozenset({"arxiv.org", HOST}), max_redirects=3)
_ID = re.compile(ARXIV_ID)
_BATCH = 50
_MAX_FEED = 10 * 1024 * 1024
_ATOM = "{http://www.w3.org/2005/Atom}"


class ArxivPdfs:
    """Downloads arXiv PDFs and looks up arXiv titles."""

    def __init__(self, downloader: Downloader) -> None:
        self._downloader = downloader
        self._titles: dict[str, str] = {}

    def _get(self, path: str):
        reply = self._downloader.get(f"https://{HOST}/{path}", _SITE)
        if reply.status == 200:
            return reply
        reply.body.close()
        if reply.status in (403, 429):
            raise HostClosed(REFUSED)
        raise DownloadFailed(f"download failed (HTTP {reply.status})")

    def save(self, paper_id: str, dest: Path) -> str:
        """Write the latest PDF of `paper_id` to `dest`; return its SHA-256.

        Raises DownloadFailed for this PDF and HostClosed when arXiv refuses.
        """
        if not _ID.fullmatch(paper_id):
            raise DownloadFailed("not an arXiv ID")
        return self._downloader.save(self._get(f"pdf/{paper_id}"), dest)

    def fetch_titles(self, paper_ids: Iterable[str]) -> None:
        """Look up the titles of IDs not known yet, many per request.

        Raises what `save` raises.
        """
        wanted = sorted({i for i in paper_ids if _ID.fullmatch(i)} - set(self._titles))
        for start in range(0, len(wanted), _BATCH):
            batch = wanted[start : start + _BATCH]
            reply = self._get(f"api/query?max_results={_BATCH}&id_list={','.join(batch)}")
            self._titles |= dict.fromkeys(batch, "")
            self._titles |= _feed_titles(self._downloader.read(reply, _MAX_FEED))

    def agrees(self, paper_id: str, title: str) -> bool:
        """Whether arXiv's title for `paper_id` is `title`; False for an ID not looked up."""
        return bool(title_key(title)) and title_key(self._titles.get(paper_id, "")) == title_key(
            title
        )


def _feed_titles(feed: bytes) -> dict[str, str]:
    """arXiv ID -> title, from the API's Atom feed."""
    try:
        entries = ElementTree.fromstring(feed).iter(f"{_ATOM}entry")
    except ElementTree.ParseError:
        raise DownloadFailed("download failed (unreadable arXiv reply)") from None
    return {
        arxiv_id(entry.findtext(f"{_ATOM}id", "")): entry.findtext(f"{_ATOM}title", "")
        for entry in entries
    }
