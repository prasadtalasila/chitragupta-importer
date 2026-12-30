"""The papers directory as a BibTeX run finds it, and as it leaves it."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from chitragupta_importer.bibfile import ParsedBibtex, parse_bibtex
from chitragupta_importer.bibtex import render_bibliography
from chitragupta_importer.carried import ExistingEntry, existing_entries, read_bibliography
from chitragupta_importer.citekeys import (
    DROPPED_PREFIX,
    RENAMED_PREFIX,
    format_citekey_lock,
    parse_citekey_lock,
)
from chitragupta_importer.inputs import ImportRefused, check_renames, read_lock
from chitragupta_importer.network.corpus import renames_in
from chitragupta_importer.plan import (
    BIBLIOGRAPHY,
    CITEKEY_LOCK,
    FILES,
    OUTPUTS,
    PDF_LOCK,
    RENAMES_LOCK,
    check_contained,
)
from chitragupta_importer.renames import (
    block_rows,
    format_renames_lock,
    parse_renames_lock,
    render_renames_block,
)
from chitragupta_importer.sources.bib.pdf_lock import PdfRecord, format_pdf_lock, parse_pdf_lock
from chitragupta_importer.write import atomic_write

_RENAMES_BLOCK = "@comment{cg-renames"


@dataclass
class Papers:
    """The bibliography and the locks of the papers directory `out`."""

    out: Path
    parsed: ParsedBibtex
    lock: dict[str, str]
    renames: dict[str, str]
    pdfs: dict[str, PdfRecord]

    @cached_property
    def entries(self) -> list[ExistingEntry]:
        """The entries of the bibliography as it stands."""
        return existing_entries(self.parsed, self.lock, self.out / FILES)

    def record_pdf(self, citekey: str, record: PdfRecord) -> None:
        """Add a downloaded PDF to the PDF lock at once, so that a later run can resume."""
        self.pdfs[citekey] = record
        atomic_write(self.out / PDF_LOCK, format_pdf_lock(self.pdfs))

    def bibliography(self, texts: Mapping[str, str]) -> str:
        """The bibliography with `texts` (citekey -> entry) added or put in place of the old."""
        merged = {entry.citekey: entry.text for entry in self.entries} | dict(texts)
        blocks = [f"{b}\n" for b in self.parsed.others if not b.startswith(_RENAMES_BLOCK)]
        # Whether an old citekey is live again only a reference manager's run can tell,
        # so the rows it showed stay and only those of this run are added.
        shown = renames_in(self.parsed.comments).keys() | texts.keys()
        rows = {o: n for o, n in self.renames.items() if o in shown or n in shown}
        block = render_renames_block(block_rows(rows, merged.keys(), merged.keys()))
        return render_bibliography([*blocks, block], [merged[key] for key in sorted(merged)])

    def write(self, texts: Mapping[str, str]) -> None:
        """Write the rename lock, the bibliography, then the citekey lock."""
        if self.renames:
            atomic_write(self.out / RENAMES_LOCK, format_renames_lock(self.renames))
        atomic_write(self.out / BIBLIOGRAPHY, self.bibliography(texts))
        atomic_write(self.out / CITEKEY_LOCK, format_citekey_lock(self.lock))


def _parsed(path: Path, lock: Mapping[str, str]) -> ParsedBibtex:
    owned = [i for i in lock if not i.startswith((DROPPED_PREFIX, RENAMED_PREFIX))]
    if path.exists() or owned:
        return read_bibliography(path)
    return ParsedBibtex([], [])


def read_papers(out: Path, cache: str) -> Papers:
    """The papers directory at `out`, which may not exist yet.

    Refused when anything this run may write, the `cache` included, would
    leave `out`, or when an entry could not be carried over.
    """
    check_contained(out, [*OUTPUTS, cache])
    check_renames(out / CITEKEY_LOCK, out / RENAMES_LOCK)
    lock = read_lock(out / CITEKEY_LOCK, parse_citekey_lock)
    return Papers(
        out,
        _parsed(out / BIBLIOGRAPHY, lock),
        lock,
        read_lock(out / RENAMES_LOCK, parse_renames_lock),
        read_lock(out / PDF_LOCK, parse_pdf_lock),
    )


def read_input(bib: Path, out: Path) -> ParsedBibtex:
    """The user's BibTeX file; refused when it is unreadable or inside `out`."""
    if bib.resolve().is_relative_to(out.resolve()):
        raise ImportRefused(f"{bib}: is inside {out}, which this command writes")
    try:
        return parse_bibtex(bib.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as error:
        raise ImportRefused(f"{bib}: cannot read the BibTeX file ({error})") from error
