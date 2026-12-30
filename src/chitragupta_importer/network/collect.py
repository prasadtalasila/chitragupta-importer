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


def _citing_ids(matches: MatchResult, client: OpenAlexClient, per_paper: int) -> set[str]:
    """Outside IDs citing any matched work: each one's most cited and newest."""
    corpus = {work.id for work in matches.works.values()}
    found: set[str] = set()
    for citekey in sorted(matches.works):
        work_id = matches.works[citekey].id
        most_cited = client.citing(work_id, per_paper)
        found.update(most_cited)
        if len(most_cited) == per_paper:  # a shorter list already holds every citing work
            found.update(client.citing(work_id, per_paper, newest=True))
    return found - corpus


def collect(
    matches: MatchResult, client: OpenAlexClient, bounds: Bounds
) -> tuple[dict[str, Work], dict[str, Work]]:
    """The (cited, citing) candidate works, in the form `select` takes."""
    cited = _fetch(client, _cited_ids(matches, bounds.min_links))
    citing = _fetch(client, _citing_ids(matches, client, bounds.max_citing_per_paper))
    return cited, citing
