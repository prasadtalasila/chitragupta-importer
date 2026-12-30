"""What a BibTeX run did, and its rendering for the terminal."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from rich import box
from rich.console import Console
from rich.table import Table

from chitragupta_importer.network.client import Counts
from chitragupta_importer.network.console import request_cost
from chitragupta_importer.sources.bib.openalex_pdf import PRICE


@dataclass
class BibSummary:  # pylint: disable=too-many-instance-attributes
    """The outcome of a run, filled in as it goes; citekeys are the input's.

    `sources` pairs each included entry with `local`, `openalex`, `arxiv` or
    `kept`;
    `left_out` and `skipped` pair an entry with the reason; `notes` are lines to
    check; `unwritten_renames` are those a draft needs by hand.
    """

    dry_run: bool = False
    sources: list[tuple[str, str]] = field(default_factory=list)
    left_out: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    unwritten_renames: dict[str, str] = field(default_factory=dict)
    unreferenced: tuple[str, ...] = ()
    counts: Counts = field(default_factory=Counts)

    def count(self, source: str) -> int:
        """How many included entries have a PDF from `source`."""
        return [found for _, found in self.sources].count(source)


def printable(text: str) -> str:
    """The text without control characters, which a citekey may hold, for the terminal."""
    return "".join(c for c in text if c.isprintable())


def download_estimate(openalex: int, arxiv: int, interval: float) -> str:
    """The line printed before the first download: how many, their cost and the least time."""
    seconds = (openalex + arxiv) * interval
    time = f"{seconds:.0f} seconds" if seconds < 120 else f"{seconds / 60:.0f} minutes"
    return (
        f"downloading {openalex + arxiv} PDFs: {openalex} from OpenAlex"
        f" (${openalex * PRICE:.2f}), {arxiv} from arXiv; at least {time}"
    )


def _table(summary: BibSummary) -> Table:
    table = Table(box=box.SIMPLE, show_header=False, title="BibTeX import run")
    table.add_column("what")
    table.add_column("count", justify="right")
    rows = {
        "included": len(summary.sources),
        "your own PDF": summary.count("local"),
        "PDF from OpenAlex": summary.count("openalex"),
        "PDF from arXiv": summary.count("arxiv"),
        "PDF already here": summary.count("kept"),
        "left out": len(summary.left_out),
        "skipped": len(summary.skipped),
        "unreferenced files": len(summary.unreferenced),
    }
    for label, count in rows.items():
        table.add_row(label, str(count))
    cost = request_cost(summary.counts) + summary.count("openalex") * PRICE
    table.add_row("estimated OpenAlex cost", f"${cost:.4f}")
    return table


def _by_citekey(label: str, reasons: Sequence[tuple[str, str]]) -> list[str]:
    return [f"{label}: {citekey} ({reason})" for citekey, reason in reasons]


def print_bib_summary(summary: BibSummary, console: Console) -> None:
    """Print the counts, then one line per entry to check."""
    if summary.dry_run:
        console.print("dry run: nothing written", style="bold yellow", soft_wrap=True)
    console.print(_table(summary))
    lines = _by_citekey("left out", summary.left_out) + _by_citekey("skipped", summary.skipped)
    lines += summary.notes
    lines += [
        f"renamed citekey, change it in drafts by hand: {old} -> {new}"
        for old, new in summary.unwritten_renames.items()
    ]
    lines += [f"unreferenced file: {name}" for name in summary.unreferenced]
    if summary.count("openalex"):
        lines.append(
            "OpenAlex does not say which version its PDFs are: check quotes and page numbers"
        )
    for line in lines:
        console.print(printable(line), markup=False, highlight=False, soft_wrap=True)
