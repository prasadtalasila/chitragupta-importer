"""Finding the OpenAlex work of a BibTeX entry.

The `network` command compares venues; this rule does not, since OpenAlex
often names the book series where a bibliography names the conference.
"""

from dataclasses import dataclass, replace

from chitragupta_importer.byline import same_authors
from chitragupta_importer.latex import title_key
from chitragupta_importer.network.client import OpenAlexClient
from chitragupta_importer.network.works import Work
from chitragupta_importer.sources.bib.entries import BibEntry

NO_MATCH = "no match"
_MAX_YEARS_APART = 2
_PREPRINT = "preprint"


@dataclass(frozen=True)
class Match:
    """An entry's work, and the arXiv ID to use, taken from the entry if OpenAlex has none.

    `other_versions` says that OpenAlex lists another published version of the paper.
    """

    entry: BibEntry
    work: Work
    arxiv: str
    other_versions: bool = False

    @property
    def arxiv_from_bib(self) -> bool:
        """Whether the arXiv ID comes from the BibTeX file."""
        return bool(self.arxiv) and not self.work.arxiv


def agrees(entry: BibEntry, work: Work) -> bool:
    """Whether a work found by its title is the entry's paper."""
    return (
        title_key(work.title) == entry.title_key
        and not (entry.doi and work.doi and entry.doi != work.doi)
        and entry.year is not None
        and work.year is not None
        and abs(entry.year - work.year) <= _MAX_YEARS_APART
        and same_authors(entry.authors, work.raw_authors, more=entry.byline.more)
    )


def _by_identifier(entry: BibEntry, client: OpenAlexClient) -> Work | None:
    for kind, value in (("doi", entry.doi), ("arxiv", entry.arxiv)):
        work = client.work(f"{kind}:{value}") if value else None
        if work is not None and title_key(work.title) == entry.title_key:
            return work
    return None


def _preference(work: Work) -> tuple[bool, bool, bool, int]:
    """How good a version is: a PDF to be had, published, held by OpenAlex, then the latest."""
    published = work.work_type != _PREPRINT
    return bool(work.has_pdf or work.arxiv), published, work.has_pdf, work.year or 0


def _by_title(entry: BibEntry, client: OpenAlexClient) -> Match | None:
    """The best of the agreeing works, which are versions of one paper.

    An arXiv ID that only one of them gives counts for all.
    """
    results = client.search_title(entry.title.replace("&", "and"))
    found = {work.id: work for work in results if agrees(entry, work)}
    if not found:
        return None
    ids = {work.arxiv for work in found.values()} - {""}
    shared = ids.pop() if len(ids) == 1 else ""
    # Sorted, so that equally good versions give the same choice on every run.
    versions = [replace(found[i], arxiv=found[i].arxiv or shared) for i in sorted(found)]
    best = max(versions, key=_preference)
    others = any(v.work_type != _PREPRINT and v.id != best.id for v in versions)
    return Match(entry, best, best.arxiv or entry.arxiv, others)


def match_entry(entry: BibEntry, client: OpenAlexClient) -> Match | None:
    """The entry's match, or None when OpenAlex has no such paper."""
    if not entry.title_key:
        return None
    work = _by_identifier(entry, client)
    if work is not None:
        return Match(entry, work, work.arxiv or entry.arxiv)
    return _by_title(entry, client)
