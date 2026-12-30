"""Time the network command on a real Zotero library, at three bounds.

Usage: benchmark_network.py [--merge-duplicates] ZOTERO_DATA_DIR

Needs OPENALEX_API_KEY in the environment. Plans an import with no bootstrap
into a temporary directory, writing nothing outside it. Then, for each N in
50, 100 and 200, sets --max-cited, --max-citing and --max-citing-per-paper
to N and plans the network with a fresh, empty response cache (a cold build),
and prints one line of aggregate numbers:

    max=<N> requests single/list/search=<a>/<b>/<c> cost=$<x> time=<s>s
    cited kept=<k> citing kept=<k> newest kept=<k> nodes=<n> edges=<e> size=<bytes>

Prints aggregate counts, and on a refusal the refusal message; never the
key. A cold build makes thousands of requests at one per second, so the
three builds take two to three hours, and up to about $1, the whole daily
budget; run it on a day without another cold build.

Not run in CI: the Zotero data is private. Its output is never committed.
"""

import sys
import tempfile
import time
from datetime import date
from pathlib import Path

from chitragupta_importer.bootstrap import BootstrapRefused
from chitragupta_importer.citekeys import UnsafeCitekey
from chitragupta_importer.network.console import (
    LIST_COST,
    SEARCH_COST,
    make_openalex_client,
)
from chitragupta_importer.network.run import NetworkRefused, plan_network
from chitragupta_importer.network.select import Bounds
from chitragupta_importer.run import DuplicatesFound, ImportRefused, plan_import
from chitragupta_importer.sources.zotero import UnknownSchema, UnreadableLibrary

BOUNDS = (50, 100, 200)


def _bibliography(data_dir: Path, merge: bool) -> str:
    with tempfile.TemporaryDirectory() as scratch:
        try:
            plan, _ = plan_import(data_dir, Path(scratch) / "papers", None, merge)
        except DuplicatesFound as error:
            sys.exit(f"import run refused: {len(error.groups)} duplicate groups found")
        except (
            UnknownSchema,
            UnreadableLibrary,
            UnsafeCitekey,
            BootstrapRefused,
            ImportRefused,
        ) as error:
            sys.exit(f"import run refused: {error}")
    return plan.bibliography


def _cold_build(bibliography: str, limit: int) -> str:
    """Plan the network with a fresh cache and describe the build on one line."""
    bounds = Bounds(max_cited=limit, max_citing=limit, max_citing_per_paper=limit)
    with tempfile.TemporaryDirectory() as scratch:
        client = make_openalex_client(Path(scratch), interval=1.0, refresh=False, mailto=None)
        started = time.monotonic()
        plan, summary = plan_network(bibliography, "", client, bounds, date.today())
        seconds = time.monotonic() - started
    counts = summary.counts
    cost = counts.list * LIST_COST + counts.search * SEARCH_COST
    return (
        f"max={limit} requests single/list/search="
        f"{counts.single}/{counts.list}/{counts.search} cost=${cost:.4f} "
        f"time={seconds:.0f}s cited kept={summary.kept[0]} citing kept={summary.kept[1]} "
        f"newest kept={summary.newest} "
        f"nodes={summary.nodes} edges={summary.edges} size={len(plan.gexf.encode('utf-8'))}"
    )


def main(data_dir: Path, merge: bool) -> None:
    bibliography = _bibliography(data_dir, merge)
    for limit in BOUNDS:
        try:
            print(_cold_build(bibliography, limit), flush=True)
        except NetworkRefused as error:
            sys.exit(f"max={limit} refused: {error}")


if __name__ == "__main__":
    args = sys.argv[1:]
    merge_flag = "--merge-duplicates" in args
    paths = [arg for arg in args if arg != "--merge-duplicates"]
    if len(paths) != 1 or len(args) - len(paths) > 1:
        sys.exit(__doc__)
    main(Path(paths[0]), merge_flag)
