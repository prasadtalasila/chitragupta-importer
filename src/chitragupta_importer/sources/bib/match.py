"""Finding the OpenAlex work of a BibTeX entry.

The `network` command compares venues; this rule does not, since OpenAlex
often names the book series where a bibliography names the conference.
"""

from dataclasses import dataclass, replace

from chitragupta_importer.latex import title_key
from chitragupta_importer.network.client import OpenAlexClient
from chitragupta_importer.network.works import Work
from chitragupta_importer.sources.bib.entries import BibEntry, surname

NO_MATCH = "no match"
AMBIGUOUS = "ambiguous match"
_MAX_YEARS_APART = 2
_PREPRINT = "preprint"


@dataclass(frozen=True)
class Match:
    """An entry's work, and the arXiv ID to use, taken from the entry if OpenAlex has none."""

    entry: BibEntry
    work: Work
    arxiv: str

    @property
    def arxiv_from_bib(self) -> bool:
        """Whether the arXiv ID comes from the BibTeX file."""
        return bool(self.arxiv) and not self.work.arxiv


def _authors_agree(entry: BibEntry, work: Work) -> bool:
    """Whether the surnames are the same, or, with `and others`, are all among the work's."""
    ours = sorted(map(surname, entry.authors))
    theirs = sorted(map(surname, work.raw_authors))
    if entry.more_authors:
        return bool(ours) and set(ours) <= set(theirs)
    return bool(ours) and ours == theirs


def agrees(entry: BibEntry, work: Work) -> bool:
    """Whether a work found by its title is the entry's paper."""
    return (
        title_key(work.title) == entry.title_key
        and not (entry.doi and work.doi and entry.doi != work.doi)
        and entry.year is not None
        and work.year is not None
        and abs(entry.year - work.year) <= _MAX_YEARS_APART
        and _authors_agree(entry, work)
    )


def _by_identifier(entry: BibEntry, client: OpenAlexClient) -> Work | None:
    for kind, value in (("doi", entry.doi), ("arxiv", entry.arxiv)):
        work = client.work(f"{kind}:{value}") if value else None
        if work is not None and title_key(work.title) == entry.title_key:
            return work
    return None


def _by_title(entry: BibEntry, client: OpenAlexClient) -> Work | str:
    """The one agreeing work; a published one wins over its preprints and gets their arXiv ID."""
    results = client.search_title(entry.title.replace("&", "and"))
    found = {work.id: work for work in results if agrees(entry, work)}
    if not found:
        return NO_MATCH
    published = [work for work in found.values() if work.work_type != _PREPRINT]
    chosen = list(found.values()) if len(found) == 1 else published
    if len(chosen) != 1:
        return AMBIGUOUS
    work = chosen[0]
    arxiv = {twin.arxiv for twin in found.values()} - {""}
    return replace(work, arxiv=work.arxiv or (arxiv.pop() if len(arxiv) == 1 else ""))


def match_entry(entry: BibEntry, client: OpenAlexClient) -> Match | str:
    """The entry's match, or the reason there is none: NO_MATCH or AMBIGUOUS."""
    if not entry.title_key:
        return NO_MATCH
    work = _by_identifier(entry, client) or _by_title(entry, client)
    return work if isinstance(work, str) else Match(entry, work, work.arxiv or entry.arxiv)
