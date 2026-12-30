"""The real OpenAlex client and PDF sources of a BibTeX run."""

from datetime import timedelta
from pathlib import Path

from chitragupta_importer.network.cache import ResponseCache
from chitragupta_importer.network.client import OpenAlexClient, SystemClock
from chitragupta_importer.network.console import openalex_key
from chitragupta_importer.network.run import CACHE
from chitragupta_importer.network.transport import urllib_transport
from chitragupta_importer.network.works import BIB_SELECT
from chitragupta_importer.sources.bib.arxiv import ArxivPdfs
from chitragupta_importer.sources.bib.download import Downloader, urllib_open
from chitragupta_importer.sources.bib.finder import PdfFinder
from chitragupta_importer.sources.bib.local_pdf import PdfFolder
from chitragupta_importer.sources.bib.openalex_pdf import OpenAlexPdfs
from chitragupta_importer.sources.bib.run import Progress, Tools


class DryRunCache(ResponseCache):
    """Reads the cache on disk but keeps new responses in memory."""

    def __init__(self, directory: Path, now) -> None:
        super().__init__(directory, now)
        self._kept: dict[str, tuple[int, bytes]] = {}

    def get(self, key: str, max_age: timedelta) -> tuple[int, bytes] | None:
        """The response of this run, else the one on disk."""
        return self._kept.get(key) or super().get(key, max_age)

    def put(self, key: str, status: int, body: bytes) -> None:
        """Keep the response in memory."""
        self._kept[key] = (status, body)


def make_tools(
    out: Path, progress: Progress, *, dry_run: bool, pdf_dir: Path | None = None
) -> Tools:
    """The tools for `out`, with the user's own PDFs in `pdf_dir`.

    NetworkRefused when OPENALEX_API_KEY is not set, ImportRefused when the
    two directories overlap.
    """
    folder = None if pdf_dir is None else PdfFolder(pdf_dir, out)
    key = openalex_key()
    clock = SystemClock()
    cache = (DryRunCache if dry_run else ResponseCache)(out / CACHE, clock.now)
    client = OpenAlexClient(key, cache, urllib_transport, clock, select=BIB_SELECT)
    downloader = Downloader(urllib_open, clock)
    finder = PdfFinder(OpenAlexPdfs(downloader, key), ArxivPdfs(downloader))
    return Tools(client, finder, progress, folder)
