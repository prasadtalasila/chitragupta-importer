"""The network run's client factory and its summary rendered with rich."""

import os
from pathlib import Path

from rich import box
from rich.console import Console
from rich.table import Table

from chitragupta_importer.network.cache import ResponseCache
from chitragupta_importer.network.client import Counts, OpenAlexClient, SystemClock
from chitragupta_importer.network.run import CACHE, NetworkRefused, NetworkSummary
from chitragupta_importer.network.transport import urllib_transport

KEY_VARIABLE = "OPENALEX_API_KEY"
MATCH_KINDS = ("pinned", "doi", "arxiv", "search")
LIST_COST = 0.0001
SEARCH_COST = 0.001
LISTED_CITEKEYS = 5


def openalex_key() -> str:
    """The OpenAlex API key from the environment; NetworkRefused when there is none."""
    key = os.environ.get(KEY_VARIABLE, "").strip()
    if not key:
        raise NetworkRefused(
            f"{KEY_VARIABLE} is not set; get a free key at https://openalex.org/settings/api"
        )
    return key


def request_cost(counts: Counts) -> float:
    """The estimated price of the requests, in US dollars."""
    return counts.list * LIST_COST + counts.search * SEARCH_COST


def make_openalex_client(
    out: Path, *, interval: float, refresh: bool, mailto: str | None
) -> OpenAlexClient:
    """The OpenAlex client for `out`, keyed from the environment, caching under `out`."""
    key = openalex_key()
    clock = SystemClock()
    cache = ResponseCache(out / CACHE, clock.now)
    return OpenAlexClient(
        key, cache, urllib_transport, clock, interval=interval, refresh=refresh, mailto=mailto
    )


def _request_rows(counts: Counts) -> list[tuple[str, str]]:
    rows = [
        ("requests: single", str(counts.single)),
        ("requests: list", str(counts.list)),
        ("requests: search", str(counts.search)),
        ("cache hits", str(counts.cache_hits)),
        ("estimated cost", f"${request_cost(counts):.4f}"),
    ]
    if counts.remaining is not None:
        rows.append(("remaining budget", counts.remaining))
    return rows


def _counts(summary: NetworkSummary) -> Table:
    table = Table(box=box.SIMPLE, show_header=False, title="Citation network")
    table.add_column("what")
    table.add_column("count", justify="right")
    for kind in MATCH_KINDS:
        table.add_row(f"matched ({kind})", str(summary.matched.get(kind, 0)))
    for reason, citekeys in summary.unmatched.items():
        table.add_row(f"unmatched ({reason})", str(len(citekeys)))
    table.add_row("lock rewrites", str(summary.rewrites))
    for role, seen, kept in (("cited", *_pair(summary, 0)), ("citing", *_pair(summary, 1))):
        table.add_row(f"{role} seen", str(seen))
        table.add_row(f"{role} kept", str(kept))
    table.add_row("newest citing kept", str(summary.newest))
    table.add_row("nodes", str(summary.nodes))
    table.add_row("edges", str(summary.edges))
    for label, value in _request_rows(summary.counts):
        table.add_row(label, value)
    return table


def _pair(summary: NetworkSummary, index: int) -> tuple[int, int]:
    return summary.seen[index], summary.kept[index]


def print_network_summary(summary: NetworkSummary, console: Console) -> None:
    """Print the counts table, then the first citekeys of each unmatched reason."""
    console.print(_counts(summary))
    for reason, citekeys in summary.unmatched.items():
        for citekey in citekeys[:LISTED_CITEKEYS]:
            holder = summary.same_work.get(citekey)
            also = f" (same work as {holder})" if holder else ""
            console.print(f"unmatched ({reason}): {citekey}{also}", markup=False, highlight=False)
