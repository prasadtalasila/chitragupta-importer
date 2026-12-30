"""Collect cited and citing candidates from OpenAlex."""

from collections import Counter

from chitragupta_importer.network.client import OpenAlexClient
from chitragupta_importer.network.matching import MatchResult
from chitragupta_importer.network.select import Bounds
from chitragupta_importer.network.works import Work


def _fetch(client: OpenAlexClient, ids: set[str]) -> dict[str, Work]:
    """The works for `ids`, requested in sorted order and keyed by returned ID."""
    return {work.id: work for work in client.works_by_ids(sorted(ids))}


def _cited_ids(matches: MatchResult, min_links: int) -> set[str]:
    """Outside IDs cited by at least `min_links` corpus papers."""
    corpus = {work.id for work in matches.works.values()}
    links = Counter(
        ref
        for work in matches.works.values()
        for ref in set(work.referenced_works)
        if ref not in corpus
    )
    return {ref for ref, count in links.items() if count >= min_links}


def _citing_ids(
    matches: MatchResult, client: OpenAlexClient, bounds: Bounds
) -> tuple[set[str], set[str]]:
    """Outside IDs among the (most cited, newest) works citing each matched work."""
    corpus = {work.id for work in matches.works.values()}
    limit = bounds.max_citing_per_paper
    most_cited: set[str] = set()
    newest: set[str] = set()
    for citekey in sorted(matches.works):
        work_id = matches.works[citekey].id
        found = client.citing(work_id, limit)
        most_cited.update(found)
        # A list shorter than the limit already holds every citing work.
        if bounds.max_newest_citing and len(found) == limit:
            newest.update(client.citing(work_id, limit, newest=True))
    return most_cited - corpus, newest - corpus


def collect(
    matches: MatchResult, client: OpenAlexClient, bounds: Bounds
) -> tuple[dict[str, Work], dict[str, Work], dict[str, Work]]:
    """The (cited, citing, newest) candidate works, in the form `select` takes."""
    cited = _fetch(client, _cited_ids(matches, bounds.min_links))
    most_cited_ids, newest_ids = _citing_ids(matches, client, bounds)
    citing = _fetch(client, most_cited_ids)
    newest = _fetch(client, newest_ids - most_cited_ids)
    newest |= {i: work for i, work in citing.items() if i in newest_ids}
    return cited, citing, newest
