"""The `chitragupta-importer` command line."""

import datetime
from pathlib import Path

import rich_click as click
from rich.console import Console
from rich.text import Text

from chitragupta_importer.bootstrap import BootstrapRefused
from chitragupta_importer.citekeys import UnsafeCitekey
from chitragupta_importer.console import print_error, print_summary
from chitragupta_importer.network.console import make_openalex_client, print_network_summary
from chitragupta_importer.network.run import NetworkRefused, write_network
from chitragupta_importer.network.select import Bounds
from chitragupta_importer.run import ImportRefused, WriteFailed, import_zotero
from chitragupta_importer.sources.bib.report import print_bib_summary
from chitragupta_importer.sources.bib.run import import_bib
from chitragupta_importer.sources.bib.tools import make_tools
from chitragupta_importer.sources.pdf.cli import pdfs
from chitragupta_importer.sources.zotero import UnknownSchema, UnreadableLibrary

REFUSALS = (
    UnknownSchema,
    UnreadableLibrary,
    UnsafeCitekey,
    BootstrapRefused,
    ImportRefused,
    WriteFailed,
)
NETWORK_REFUSALS = (NetworkRefused, WriteFailed)

BIB_REFUSALS = (ImportRefused, NetworkRefused, WriteFailed)

EXAMPLES = Text.from_markup(
    """[b]Examples[/]

First import run, checked before anything is written:
  chitragupta-importer zotero --data-dir ~/Zotero --out papers \\
      --bootstrap old.bib --merge-duplicates --dry-run

The same first import run, for real:
  chitragupta-importer zotero --data-dir ~/Zotero --out papers \\
      --bootstrap old.bib --merge-duplicates

Every later import run (no --bootstrap; the locks hold the citekeys):
  chitragupta-importer zotero --data-dir ~/Zotero --out papers \\
      --merge-duplicates

Import a BibTeX file, with PDFs from OpenAlex and arXiv
(OPENALEX_API_KEY must be set):
  chitragupta-importer bib --bib refs.bib --out papers --dry-run
  chitragupta-importer bib --bib refs.bib --out papers

The same, using your own PDFs first:
  chitragupta-importer bib --bib refs.bib --pdf-dir pdfs --out papers

Import a folder of PDFs, without any network:
  chitragupta-importer pdfs --pdf-dir pdfs --out papers

Build the citation network from the imported bibliography
(OPENALEX_API_KEY must be set):
  chitragupta-importer network --out papers"""
)


@click.group(epilog=EXAMPLES)
@click.version_option(package_name="chitragupta-importer")
def main() -> None:
    """Import a reference manager's library into a papers/ directory for chitragupta."""


main.add_command(pdfs)


@main.command("zotero", epilog=EXAMPLES)
@click.option_panel("Locations", options=["--data-dir", "--out", "--bootstrap"])
@click.option_panel("Behaviour", options=["--merge-duplicates", "--dry-run"])
@click.option(
    "--data-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Zotero data directory, holding zotero.sqlite and storage/; only read. Zotero shows"
    " it under Zotero Settings → Advanced → Files and Folders.",
)
@click.option(
    "--out",
    required=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Papers directory to write; created if missing. Nothing is written outside it.",
)
@click.option(
    "--bootstrap",
    "bootstrap_from",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Existing bibliography whose citekeys to freeze in a new citekey lock;"
    " first import run only.",
)
@click.option(
    "--merge-duplicates",
    is_flag=True,
    help="Merge each duplicate group into one item instead of refusing the import run.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print the summary a real import run would print, but write nothing.",
)
def zotero(
    data_dir: Path, out: Path, bootstrap_from: Path | None, merge_duplicates: bool, dry_run: bool
) -> None:
    """Import the personal Zotero library into a papers directory.

    Reads zotero.sqlite read-only, writes the bibliography, the locks and the
    main PDFs under --out, and prints a summary. A refused import run writes
    nothing and exits 1.
    """
    try:
        summary = import_zotero(
            data_dir, out, bootstrap_from, merge_duplicates=merge_duplicates, dry_run=dry_run
        )
    except REFUSALS as error:
        print_error(str(error), Console(stderr=True))
        raise SystemExit(1) from error
    print_summary(summary, Console())


@main.command("bib", epilog=EXAMPLES)
@click.option_panel("Locations", options=["--bib", "--pdf-dir", "--out"])
@click.option_panel("Behaviour", options=["--dry-run"])
@click.option(
    "--bib",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="BibTeX file to import; only read.",
)
@click.option(
    "--pdf-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of your own PDFs; only read. An entry's file field gives the name of a PDF"
    " directly inside it, without a path. Without this option the field is ignored.",
)
@click.option(
    "--out",
    required=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Papers directory to update; created if missing. Nothing is written outside it.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Look the entries up and print the summary, but download and write nothing.",
)
def bib(bib: Path, pdf_dir: Path | None, out: Path, dry_run: bool) -> None:
    """Import a BibTeX file, with your own PDFs or those of OpenAlex and arXiv.

    Adds to the papers directory the entries with a PDF in --pdf-dir, and
    those that OpenAlex knows and whose PDF OpenAlex or arXiv holds; lists the
    others with the reason. Never removes an entry, and leaves papers imported
    from Zotero alone. Needs OPENALEX_API_KEY in the environment; a PDF from
    OpenAlex costs $0.01 of the free $1 a day. Downloads are 10 seconds apart.
    """
    try:
        tools = make_tools(out, click.echo, dry_run=dry_run, pdf_dir=pdf_dir)
        summary = import_bib(bib, out, tools, dry_run=dry_run)
    except BIB_REFUSALS as error:
        print_error(str(error), Console(stderr=True))
        raise SystemExit(1) from error
    print_bib_summary(summary, Console())


def _bound(name: str, default: int, text: str, minimum: int = 1):
    """An option that limits the size of the network."""
    kind = click.IntRange(min=minimum)
    return click.option(name, default=default, show_default=True, type=kind, help=text)


@main.command("network")
@click.option_panel("Locations", options=["--out"])
@click.option_panel(
    "Bounds",
    options=(
        "--max-cited --max-citing --max-newest-citing --max-citing-per-paper --min-links"
    ).split(),
)
@click.option_panel("OpenAlex", options=["--request-interval", "--refresh", "--mailto"])
@click.option(
    "--out",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Papers directory holding bibliography.bib; the network, its lock and the response"
    " cache are written inside it.",
)
@_bound("--max-cited", 50, "Most papers cited by the library to keep.")
@_bound("--max-citing", 50, "Most papers citing the library to keep.")
@_bound(
    "--max-newest-citing",
    20,
    "Newest papers citing the library to keep as well; 0 for none.",
    minimum=0,
)
@_bound(
    "--max-citing-per-paper",
    50,
    "Most citing papers to fetch for each library paper: the most cited, then the newest.",
)
@_bound("--min-links", 3, "Fewest links to the library an outside paper needs to be kept.")
@click.option(
    "--request-interval",
    default=1.0,
    show_default=True,
    type=click.FloatRange(min=1.0),
    help="Seconds between OpenAlex requests; at least 1.",
)
@click.option("--refresh", is_flag=True, help="Ignore the response cache and fetch again.")
@click.option("--mailto", help="Contact email sent to OpenAlex for its polite pool.")
def network(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    out: Path,
    max_cited: int,
    max_citing: int,
    max_newest_citing: int,
    max_citing_per_paper: int,
    min_links: int,
    request_interval: float,
    refresh: bool,
    mailto: str | None,
) -> None:
    """Build the OpenAlex citation network of the imported papers as GEXF.

    Reads bibliography.bib under --out, writes citation-network.gexf and
    openalex.lock beside it, and prints a summary. Needs OPENALEX_API_KEY in
    the environment. A refused run writes nothing and exits 1.
    """
    bounds = Bounds(max_cited, max_citing, max_citing_per_paper, min_links, max_newest_citing)
    try:
        client = make_openalex_client(
            out, interval=request_interval, refresh=refresh, mailto=mailto
        )
        summary = write_network(out, client, bounds, datetime.date.today())
    except NETWORK_REFUSALS as error:
        print_error(str(error), Console(stderr=True))
        raise SystemExit(1) from error
    print_network_summary(summary, Console())


if __name__ == "__main__":  # pragma: no cover
    main()
