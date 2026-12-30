"""Select the citation network within bounds (pure, no I/O)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from chitragupta_importer.network.matching import MatchResult
from chitragupta_importer.network.rules import same_title
from chitragupta_importer.network.works import Work


@dataclass(frozen=True)
class Bounds:
    """How much of the network to keep."""

    max_cited: int = 50
    max_citing: int = 50
    max_citing_per_paper: int = 50
    min_links: int = 3
    max_newest_citing: int = 20


@dataclass(frozen=True)
class Selection:
    """Kept outside papers, edges (citing, cited), title look-alikes, counts seen.

    `newest` holds the IDs kept only for being among the newest citing papers.
    """

    external: dict[str, Work]
    edges: list[tuple[str, str]]
    maybe_corpus: dict[str, str]
    seen: tuple[int, int]
    newest: tuple[str, ...] = ()


def _alias_map(matches: MatchResult, pools: Iterable[Mapping[str, Work]]) -> dict[str, str]:
    """Node ID for each work ID that is, or duplicates by DOI, a corpus paper."""
    alias = {work.id: citekey for citekey, work in matches.works.items()}
    by_doi = {work.doi: citekey for citekey, work in matches.works.items() if work.doi}
    for pool in pools:
        for work in pool.values():
            if work.doi in by_doi:
                alias.setdefault(work.id, by_doi[work.doi])
    return alias


def _cited_links(matches: MatchResult, alias: Mapping[str, str]) -> dict[str, set[str]]:
    """Corpus citekeys citing each outside ID."""
    links: dict[str, set[str]] = {}
    for citekey, work in matches.works.items():
        for ref in work.referenced_works:
            node = alias.get(ref, ref)
            if node not in matches.works:
                links.setdefault(node, set()).add(citekey)
    return links


def _corpus_edges(matches: MatchResult, alias: Mapping[str, str]) -> set[tuple[str, str]]:
    """(a, b) when corpus paper a cites corpus paper b."""
    return {
        (citekey, alias[ref])
        for citekey, work in matches.works.items()
        for ref in work.referenced_works
        if alias.get(ref) in matches.works and alias[ref] != citekey
    }


def _citing_links(
    matches: MatchResult, alias: Mapping[str, str], citing: Mapping[str, Work]
) -> dict[str, set[str]]:
    """Corpus citekeys each outside citing work cites."""
    links: dict[str, set[str]] = {}
    for work in citing.values():
        if work.id in alias:
            continue
        cites = {alias.get(ref, ref) for ref in work.referenced_works} & matches.works.keys()
        links[work.id] = cites
    return links


def _top(
    pool: Mapping[str, Work], links: Mapping[str, set[str]], bounds: Bounds, limit: int
) -> list[str]:
    """IDs with enough links, best first: links, then citations, then ID."""
    enough = [i for i in pool if i in links and len(links[i]) >= bounds.min_links]
    enough.sort(key=lambda i: (-len(links[i]), -(pool[i].cited_by_count or 0), i))
    return enough[:limit]


def _newest(
    pool: Mapping[str, Work], links: Mapping[str, set[str]], bounds: Bounds, kept: Iterable[str]
) -> tuple[str, ...]:
    """IDs with enough links and not yet kept: newest year first, then citations, then ID."""
    skip = set(kept)
    enough = [i for i in pool if i not in skip and len(links.get(i, ())) >= bounds.min_links]
    enough.sort(key=lambda i: (-(pool[i].year or 0), -(pool[i].cited_by_count or 0), i))
    return tuple(enough[: bounds.max_newest_citing])


def _maybe_corpus(external: Mapping[str, Work], titles: Mapping[str, str]) -> dict[str, str]:
    """The first citekey whose unmatched title looks like each kept outside work."""
    found = {}
    for wid, work in external.items():
        for citekey in sorted(titles):
            if same_title(titles[citekey], work.title):
                found[wid] = citekey
                break
    return found


def select(  # pylint: disable=too-many-arguments
    matches: MatchResult,
    unmatched_titles: Mapping[str, str],
    cited: Mapping[str, Work],
    citing: Mapping[str, Work],
    bounds: Bounds,
    *,
    newest: Mapping[str, Work] = MappingProxyType({}),
) -> Selection:
    """Choose the outside papers and edges to draw, within the bounds.

    `newest` only fills its own places, so it never displaces a cited or citing paper.
    """
    alias = _alias_map(matches, (cited, citing, newest))
    cited_by = _cited_links(matches, alias)
    citing_of = _citing_links(matches, alias, {**newest, **citing})
    cited_pool = {w.id: w for w in cited.values() if w.id not in alias}
    kept_cited = _top(cited_pool, cited_by, bounds, bounds.max_cited)
    kept_citing = _top(citing, citing_of, bounds, bounds.max_citing)
    kept_newest = _newest(newest, citing_of, bounds, (*kept_cited, *kept_citing))
    edges = _corpus_edges(matches, alias)
    kept = dict.fromkeys((*kept_cited, *kept_citing, *kept_newest))
    edges |= {(c, i) for i in kept for c in cited_by.get(i, ())}
    edges |= {(i, c) for i in kept for c in citing_of.get(i, ())}
    external = {i: cited_pool.get(i) or citing.get(i) or newest[i] for i in kept}
    return Selection(
        external=external,
        edges=sorted(edges),
        maybe_corpus=_maybe_corpus(external, unmatched_titles),
        seen=(len(cited_by), len(citing)),
        newest=kept_newest,
    )
