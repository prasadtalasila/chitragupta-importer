"""Getting the PDF of a match: the user's own first, then OpenAlex's copy, then arXiv."""

from collections.abc import Iterable
from pathlib import Path

from chitragupta_importer.sources.bib.arxiv import ArxivPdfs
from chitragupta_importer.sources.bib.download import DownloadFailed, HostClosed
from chitragupta_importer.sources.bib.local_pdf import save_local
from chitragupta_importer.sources.bib.match import Match
from chitragupta_importer.sources.bib.openalex_pdf import OpenAlexPdfs
from chitragupta_importer.sources.bib.pdf_lock import LOCAL, PdfRecord

NO_PDF = "no PDF at OpenAlex or arXiv"
TITLE_DIFFERS = "arXiv title differs"


class NoPdf(Exception):
    """A match left without a PDF; the message is the reason."""


def _named_by_user(match: Match) -> bool:
    """Whether the user's own entry names the arXiv ID, which then needs no title check."""
    return match.arxiv == match.entry.arxiv


class PdfFinder:
    """Tries each source in turn and remembers one that has closed."""

    def __init__(self, openalex: OpenAlexPdfs, arxiv: ArxivPdfs) -> None:
        self._openalex = openalex
        self._arxiv = arxiv
        self._closed: dict[str, str] = {}

    def check_titles(self, matches: Iterable[Match]) -> None:
        """Look up, in few requests, the arXiv titles of the matches that start with arXiv.

        A failure is not final: `_check_title` asks again for each match.
        """
        remote = [m for m in matches if m.local is None and not m.work.has_pdf]
        ids = {m.arxiv for m in remote if not _named_by_user(m)}
        try:
            self._arxiv.fetch_titles(ids - {""})
        except DownloadFailed:
            pass
        except HostClosed as closed:
            self._closed["arxiv"] = str(closed)

    def _check_title(self, match: Match) -> None:
        if _named_by_user(match):
            return
        self._arxiv.fetch_titles([match.arxiv])
        if not self._arxiv.agrees(match.arxiv, match.entry.title):
            raise NoPdf(TITLE_DIFFERS)

    def expected(self, match: Match) -> str:
        """The source `fetch` would try first: `local`, `openalex` or `arxiv`.

        Downloads nothing. Raises NoPdf when there is none.
        """
        if match.local is not None:
            return LOCAL
        if match.work.has_pdf:
            return "openalex"
        if not match.arxiv:
            raise NoPdf(NO_PDF)
        self._try("arxiv", lambda: self._check_title(match))
        return "arxiv"

    def _try(self, source: str, step):
        """The result of `step`; NoPdf with the reason when it fails or `source` has closed."""
        if source in self._closed:
            raise NoPdf(self._closed[source])
        try:
            return step()
        except DownloadFailed as failed:
            raise NoPdf(f"{source}: {failed}") from failed
        except HostClosed as closed:
            self._closed[source] = str(closed)
            raise NoPdf(str(closed)) from closed

    def _from_arxiv(self, match: Match, dest: Path) -> str:
        self._check_title(match)
        return self._arxiv.save(match.arxiv, dest)

    def fetch(self, match: Match, dest: Path) -> PdfRecord:
        """Copy or download the match's PDF to `dest`; raises NoPdf when no source has it.

        When OpenAlex's allowance is spent, arXiv is not tried instead: which
        copy an entry gets must not depend on the day it is imported.
        """
        local = match.local
        if local is not None:
            return PdfRecord(LOCAL, self._try(LOCAL, lambda: save_local(local, dest)))
        reasons = []
        if match.work.has_pdf:
            try:
                sha = self._try("openalex", lambda: self._openalex.save(match.work.id, dest))
                return PdfRecord(f"openalex:{match.work.id}", sha)
            except NoPdf as failed:
                if "openalex" in self._closed:
                    raise
                reasons.append(str(failed))
        if match.arxiv:
            try:
                sha = self._try("arxiv", lambda: self._from_arxiv(match, dest))
                return PdfRecord(f"arxiv:{match.arxiv}", sha)
            except NoPdf as failed:
                reasons.append(str(failed))
        raise NoPdf("; ".join(reasons) or NO_PDF)
