"""The citation corpus: the papers of the bibliography the importer wrote."""

import hashlib
import re
from dataclasses import dataclass

from bibtexparser.bparser import BibTexParser

from chitragupta_importer.normalise import normal_doi

_DOI_URL = re.compile(r"doi\.org/(10\.\S+)", re.IGNORECASE)
_ARXIV = re.compile(
    r"arxiv\.org/(?:abs|pdf)/([^\s{},]+?)(?:v\d+)?(?:\.pdf)?(?=[\s{},]|$)"
    r"|arxiv:\s*([^\s{},]+?)(?:v\d+)?(?=[\s{},]|$)",
    re.IGNORECASE,
)
_RENAMES_HEADER = "cg-renames v1"


@dataclass(frozen=True)
class CorpusPaper:  # pylint: disable=too-many-instance-attributes
    """One bibliography entry, reduced to what matching and the report need."""

    citekey: str
    doi: str
    arxiv: str
    title: str
    first_surname: str
    year: int | None
    venue: str
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Corpus:
    """The papers, the `cg-renames` rows (old to new) and the text's SHA-256."""

    papers: tuple[CorpusPaper, ...]
    renames: dict[str, str]
    sha256: str


def _doi(entry: dict[str, str]) -> str:
    if entry.get("doi", "").strip():
        return normal_doi(entry["doi"])
    found = _DOI_URL.search(entry.get("url", ""))
    return normal_doi(found.group(1)) if found else ""


def _arxiv(entry: dict[str, str]) -> str:
    for name in ("url", "eprint", "journal", "note"):
        found = _ARXIV.search(entry.get(name, ""))
        if found:
            return found.group(1) or found.group(2)
    return ""


def _first_surname(author: str) -> str:
    first = author.split(" and ")[0].replace("{", "").replace("}", "").strip()
    family = first.split(",")[0] if "," in first else first
    words = family.split()
    return words[-1].lower() if words else ""


def _year(entry: dict[str, str]) -> int | None:
    value = entry.get("year", "").strip()
    return int(value) if re.fullmatch(r"\d{4}", value) else None


def _paper(entry: dict[str, str]) -> CorpusPaper:
    doi = _doi(entry)
    title = entry.get("title", "").strip()
    year = _year(entry)
    venue = entry.get("journal", "").strip() or entry.get("booktitle", "").strip()
    author = entry.get("author", "").strip()
    checks = {"doi": doi, "title": title, "author": author, "year": year, "venue": venue}
    return CorpusPaper(
        citekey=entry["ID"],
        doi=doi,
        arxiv=_arxiv(entry),
        title=title,
        first_surname=_first_surname(author),
        year=year,
        venue=venue,
        missing=tuple(name for name, value in checks.items() if not value),
    )


def _renames(comments: list[str]) -> dict[str, str]:
    renames: dict[str, str] = {}
    for comment in comments:
        lines = comment.strip().splitlines()
        if lines and lines[0].strip() == _RENAMES_HEADER:
            for line in lines[1:]:
                # bibtexparser expands the tab; citekeys hold no whitespace.
                old, _, new = line.strip().partition(" ")
                if new:
                    renames[old] = new.strip()
    return renames


def read_corpus(text: str) -> Corpus:
    """Read the bibliography text into its papers, renames and hash."""
    parser = BibTexParser(common_strings=True, ignore_nonstandard_types=False)
    database = parser.parse(text)
    papers = sorted(map(_paper, database.entries), key=lambda paper: paper.citekey)
    return Corpus(
        papers=tuple(papers),
        renames=_renames(database.comments),
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
