"""The network run: read the bibliography, build the network, write it.

Everything that can refuse or fail happens before the first write, so a
refused or failed run leaves `citation-network.gexf` and `openalex.lock` as
they were. Only the response cache grows.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from chitragupta_importer.network.client import Counts, OpenAlexClient, OpenAlexFailed
from chitragupta_importer.network.collect import collect
from chitragupta_importer.network.corpus import Corpus, read_corpus
from chitragupta_importer.network.gexf import build_graph, description_for, gexf_text
from chitragupta_importer.network.lock import (
    carry_renames,
    format_openalex_lock,
    parse_openalex_lock,
)
from chitragupta_importer.network.matching import MatchResult, match_corpus
from chitragupta_importer.network.select import Bounds, Selection, select
from chitragupta_importer.run import BIBLIOGRAPHY, WriteFailed
from chitragupta_importer.write import atomic_write, first_outside

NETWORK = "citation-network.gexf"
OPENALEX_LOCK = "openalex.lock"
CACHE = ".openalex-cache"


class NetworkRefused(Exception):
    """A network run that cannot start or finish; nothing was written."""


@dataclass(frozen=True)
class NetworkSummary:  # pylint: disable=too-many-instance-attributes
    """What a network run found, for the report."""

    matched: dict[str, int]
    unmatched: dict[str, list[str]]
    rewrites: int
    seen: tuple[int, int]
    kept: tuple[int, int]
    nodes: int
    edges: int
    counts: Counts
    same_work: dict[str, str] = field(default_factory=dict)
    newest: int = 0


@dataclass(frozen=True)
class NetworkPlan:
    """The two files a network run writes."""

    gexf: str
    lock: str


def _parse_lock(lock_text: str, corpus: Corpus) -> dict[str, str]:
    try:
        lock = parse_openalex_lock(lock_text, corpus.renames)
    except ValueError as error:
        raise NetworkRefused(f"{OPENALEX_LOCK}: malformed lock file ({error})") from error
    return carry_renames(lock, corpus.renames)


def _match_and_collect(corpus: Corpus, lock, client: OpenAlexClient, bounds: Bounds):
    try:
        matches = match_corpus(corpus, lock, client)
        return matches, *collect(matches, client, bounds)
    except OpenAlexFailed as error:
        raise NetworkRefused(
            f"OpenAlex request failed: {error} (cached responses kept; rerun to resume)"
        ) from error


def _unmatched_by_reason(matches: MatchResult) -> dict[str, list[str]]:
    reasons: dict[str, list[str]] = {}
    for citekey in sorted(matches.unmatched):
        reasons.setdefault(matches.unmatched[citekey].reason, []).append(citekey)
    return reasons


def _kept(selection: Selection, corpus: Corpus) -> tuple[int, int]:
    """External nodes a corpus node cites, and those citing one but not kept as newest."""
    keys = {paper.citekey for paper in corpus.papers}
    cited = {b for a, b in selection.edges if a in keys and b not in keys}
    citing = {a for a, b in selection.edges if b in keys and a not in keys}
    return len(cited), len(citing) - len(selection.newest)


def plan_network(
    bibliography: str,
    lock_text: str,
    client: OpenAlexClient,
    bounds: Bounds,
    today: date,
) -> tuple[NetworkPlan, NetworkSummary]:
    """The files a network run would write and its summary; writes only the cache."""
    corpus = read_corpus(bibliography)
    matches, cited, citing, newest = _match_and_collect(
        corpus, _parse_lock(lock_text, corpus), client, bounds
    )
    titles = {p.citekey: p.title for p in corpus.papers if p.citekey in matches.unmatched}
    selection = select(matches, titles, cited, citing, bounds, newest=newest)
    graph = build_graph(corpus, matches, selection, today)
    summary = NetworkSummary(
        matched=dict(Counter(matches.how.values())),
        unmatched=_unmatched_by_reason(matches),
        rewrites=matches.rewrites,
        seen=selection.seen,
        kept=_kept(selection, corpus),
        newest=len(selection.newest),
        nodes=graph.number_of_nodes(),
        edges=graph.number_of_edges(),
        counts=client.counts,
        same_work={key: why.holder for key, why in matches.unmatched.items() if why.holder},
    )
    plan = NetworkPlan(
        gexf_text(graph, description_for(corpus, bounds)), format_openalex_lock(matches.lock)
    )
    return plan, summary


def _read(path: Path, what: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise NetworkRefused(f"{path}: cannot read the {what} ({error})") from error


def write_network(
    out_dir: Path, client: OpenAlexClient, bounds: Bounds, today: date
) -> NetworkSummary:
    """Build the network from `out_dir/bibliography.bib`, then write the GEXF and the lock."""
    outside = first_outside(out_dir, (NETWORK, OPENALEX_LOCK, CACHE))
    if outside is not None:
        raise NetworkRefused(f"{outside}: resolves outside {out_dir}")
    bibliography = out_dir / BIBLIOGRAPHY
    if not bibliography.exists():
        raise NetworkRefused(f"no {BIBLIOGRAPHY} in {out_dir}; run an import first")
    lock_path = out_dir / OPENALEX_LOCK
    lock_text = _read(lock_path, "lock file") if lock_path.exists() else ""
    text = _read(bibliography, "bibliography")
    plan, summary = plan_network(text, lock_text, client, bounds, today)
    try:
        atomic_write(out_dir / NETWORK, plan.gexf)
        atomic_write(lock_path, plan.lock)
    except OSError as error:
        raise WriteFailed(
            f"{error.filename or out_dir}: cannot write the network ({error.strerror or error})"
        ) from error
    return summary
