"""The `pdfs` command."""

from importlib import import_module
from pathlib import Path

import rich_click as click
from rich.console import Console

from chitragupta_importer.console import print_error
from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.plan import WriteFailed
from chitragupta_importer.sources.pdf.report import print_pdf_summary
from chitragupta_importer.sources.pdf.run import import_pdfs

_INSTALL = "the pdfs command needs PyMuPDF: pip install 'chitragupta-importer[pdf]'"


def _require_pymupdf() -> None:
    try:
        import_module("pymupdf")
    except ImportError as error:
        raise ImportRefused(_INSTALL) from error


@click.command("pdfs")
@click.option_panel("Locations", options=["--pdf-dir", "--out"])
@click.option_panel("Behaviour", options=["--dry-run"])
@click.option(
    "--pdf-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of PDFs; only read. Each PDF directly inside it gets an entry.",
)
@click.option(
    "--out",
    required=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Papers directory to add to; created if missing. Nothing is written outside it.",
)
@click.option("--dry-run", is_flag=True, help="Print the summary, but write nothing.")
def pdfs(pdf_dir: Path, out: Path, dry_run: bool) -> None:
    """Add a folder of PDFs, using only what each file says about itself.

    Reads each PDF's metadata and first page, without any network. Only adds:
    a PDF that matches an entry by file, DOI or title is skipped. Needs the
    `pdf` extra (PyMuPDF).
    """
    try:
        _require_pymupdf()
        summary = import_pdfs(pdf_dir, out, dry_run=dry_run)
    except (ImportRefused, WriteFailed) as error:
        print_error(str(error), Console(stderr=True))
        raise SystemExit(1) from error
    print_pdf_summary(summary, Console())
