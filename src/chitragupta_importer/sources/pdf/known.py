"""The papers already in the bibliography, against which each PDF is checked."""

from collections.abc import Iterable

from chitragupta_importer.byline import Byline
from chitragupta_importer.carried import ExistingEntry
from chitragupta_importer.identity import Identifier
from chitragupta_importer.sources.bib.entries import BibEntry
from chitragupta_importer.sources.bib.pdf_lock import PdfRecord


def _identifiers(entry: BibEntry, sha256: str) -> set[Identifier]:
    found = {("pdf", sha256)}
    return found | ({("doi", entry.doi)} if entry.doi else set())


class Known:
    """Looks a paper up by PDF, DOI, byline and title, the surest first."""

    def __init__(self, entries: Iterable[ExistingEntry], pdfs: dict[str, PdfRecord]) -> None:
        self._identifiers: dict[Identifier, str] = {}
        self._bylines: list[tuple[Byline, str]] = []
        self._titles: dict[str, str] = {}
        for entry in entries:
            found = set(entry.identifiers)
            if entry.citekey in pdfs:
                found.add(("pdf", pdfs[entry.citekey].sha256))
            self._note(entry.citekey, found, entry.byline)

    def _note(self, citekey: str, identifiers: set[Identifier], byline: Byline) -> None:
        for identifier in identifiers:
            self._identifiers.setdefault(identifier, citekey)
        self._bylines.append((byline, citekey))
        if byline.title:
            self._titles.setdefault(byline.title, citekey)

    def add(self, citekey: str, entry: BibEntry, sha256: str) -> None:
        """Remember a paper this run adds."""
        self._note(citekey, _identifiers(entry, sha256), entry.byline)

    def clash(self, entry: BibEntry, sha256: str) -> str:
        """Why the paper is one the bibliography may have; "" when nothing matches."""
        for kind, value in sorted(_identifiers(entry, sha256), key=lambda i: i[0] != "pdf"):
            if holder := self._identifiers.get((kind, value)):
                return f"same {'PDF' if kind == 'pdf' else 'DOI'} as {holder}"
        for byline, holder in self._bylines:
            if byline.agrees(entry.byline):
                return f"same title, authors and year as {holder}"
        holder = self._titles.get(entry.title_key)
        return f"same title as {holder}" if holder else ""
