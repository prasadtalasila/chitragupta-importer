"""The papers already in the bibliography, against which each PDF is checked."""

from collections.abc import Iterable
from pathlib import Path

from chitragupta_importer.bibfile import file_parts
from chitragupta_importer.byline import Byline
from chitragupta_importer.carried import ExistingEntry
from chitragupta_importer.identity import Identifier, link_identifiers
from chitragupta_importer.normalise import hash_file
from chitragupta_importer.plan import FILES
from chitragupta_importer.sources.bib.entries import BibEntry, bib_doi

# The surest kind of match first.
_KINDS = {"pdf": "PDF", "doi": "DOI", "arxiv": "arXiv ID"}


def _identifiers(entry: BibEntry, sha256: str) -> set[Identifier]:
    return {("pdf", sha256)} | link_identifiers({entry.doi}, entry.arxiv)


def _named_pdfs(value: str, out: Path) -> set[Identifier]:
    """The hashes of the PDFs that a `file` field names inside `out/files`."""
    files = (out / FILES).resolve()
    paths = (out / (p[1] if len(p) == 3 else ":".join(p)) for p in file_parts(value))
    return {found for path in paths if (found := _hash_inside(path, files))}


def _hash_inside(path: Path, files: Path) -> Identifier | None:
    """The hash of a PDF inside `files`; None for any other path, or no path at all."""
    try:
        if path.resolve().is_relative_to(files) and path.is_file():
            return ("pdf", hash_file(path))
    except (OSError, ValueError):  # a name too long, or with a NUL
        pass
    return None


class Known:
    """Looks a paper up by PDF, DOI, byline and title, the surest first."""

    def __init__(self, entries: Iterable[ExistingEntry], out: Path) -> None:
        self._identifiers: dict[Identifier, str] = {}
        self._bylines: list[tuple[Byline, str]] = []
        self._titles: dict[str, str] = {}
        for entry in entries:
            found = entry.identifiers | _named_pdfs(entry.fields.get("file", ""), out)
            found |= link_identifiers({bib_doi(entry.fields)})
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
        for identifier in sorted(
            _identifiers(entry, sha256), key=lambda i: list(_KINDS).index(i[0])
        ):
            if holder := self._identifiers.get(identifier):
                return f"same {_KINDS[identifier[0]]} as {holder}"
        for byline, holder in self._bylines:
            if byline.agrees(entry.byline):
                return f"same title, authors and year as {holder}"
        holder = self._titles.get(entry.title_key)
        return f"same title as {holder}" if holder else ""
