"""What a `pdfs` run did, and its rendering for the terminal."""

from dataclasses import dataclass, field

from rich import box
from rich.console import Console
from rich.table import Table

from chitragupta_importer.sources.bib.report import printable


@dataclass
class PdfSummary:
    """The outcome of a run; each pair is a file name and a citekey, reason or note."""

    dry_run: bool = False
    added: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    left_out: list[tuple[str, str]] = field(default_factory=list)
    check: list[tuple[str, str]] = field(default_factory=list)


def _table(summary: PdfSummary) -> Table:
    table = Table(box=box.SIMPLE, show_header=False, title="PDF import run")
    table.add_column("what")
    table.add_column("count", justify="right")
    table.add_row("added", str(len(summary.added)))
    table.add_row("skipped", str(len(summary.skipped)))
    table.add_row("left out", str(len(summary.left_out)))
    table.add_row("titles to check", str(len(summary.check)))
    return table


def _lines(summary: PdfSummary) -> list[str]:
    keys = dict(summary.added)
    lines = [f"left out: {name} ({reason})" for name, reason in summary.left_out]
    lines += [f"skipped: {name} ({reason})" for name, reason in summary.skipped]
    return lines + [
        f"{name} -> {keys[name]}: check the title ({note.removeprefix('title ')})"
        for name, note in summary.check
    ]


def print_pdf_summary(summary: PdfSummary, console: Console) -> None:
    """Print the counts, then one line per file to look at."""
    if summary.dry_run:
        console.print("dry run: nothing written", style="bold yellow", soft_wrap=True)
    console.print(_table(summary))
    for line in _lines(summary):
        console.print(printable(line), markup=False, highlight=False, soft_wrap=True)
