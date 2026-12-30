"""The `pdfs` import run: read, skip what clashes, copy, then write.

It only adds: no entry already in the bibliography is changed or removed.
"""

from pathlib import Path

from chitragupta_importer import normalise
from chitragupta_importer.bibtex import FIELD_ORDER, encode_unpaired_braces, escape
from chitragupta_importer.network.run import CACHE
from chitragupta_importer.plan import FILES, pdf_destination, write_failed
from chitragupta_importer.sources.bib.citekeys import Citekeys
from chitragupta_importer.sources.bib.download import DownloadFailed
from chitragupta_importer.sources.bib.entries import BibEntry, bib_entry
from chitragupta_importer.sources.bib.local_pdf import LocalPdf, PdfFolder, save_local
from chitragupta_importer.sources.bib.papers import Papers, read_papers
from chitragupta_importer.sources.bib.pdf_lock import LOCAL, PdfRecord
from chitragupta_importer.sources.pdf.extract import DEFAULT_TIMEOUT, Found, read_folder
from chitragupta_importer.sources.pdf.known import Known
from chitragupta_importer.sources.pdf.report import PdfSummary

_MAX_LENGTH = 2_000


def _shortened(authors: str) -> str:
    """A list too long to write, cut after a whole name."""
    if len(authors) <= _MAX_LENGTH:
        return authors
    return authors[: _MAX_LENGTH - 10].rpartition(" and ")[0] + " and others"


def _entry(found: Found) -> BibEntry:
    kind = "article" if {"doi", "journal"} & found.fields.keys() else "misc"
    fields = dict(found.fields)
    if "author" in fields:
        fields["author"] = _shortened(fields["author"])
    fields = {name: value for name, value in fields.items() if len(value) <= _MAX_LENGTH}
    return bib_entry({"ID": "", "ENTRYTYPE": kind, **fields})


def _render(citekey: str, entry: BibEntry) -> str:
    """The entry's BibTeX text: fields in the usual order, then the PDF's path."""
    lines = [f"@{entry.entry_type}{{{citekey},\n"]
    for name in FIELD_ORDER:
        value = entry.fields.get(name, "")
        if value and name != "file":
            written = encode_unpaired_braces(value) if name == "doi" else escape(value)
            lines.append(f"\t{name} = {{{written}}},\n")
    lines.append(f"\tfile = {{Full Text PDF:files/{citekey}.pdf:application/pdf}},\n}}\n")
    return "".join(lines)


def _citekeys(papers: Papers, hashes: set[str]) -> Citekeys:
    """Citekeys that also avoid the name of any other PDF or link lying in `files/`."""
    taken = [
        path.stem
        for path in (papers.out / FILES).glob("*.pdf")
        if path.is_symlink() or (path.is_file() and normalise.hash_file(path) not in hashes)
    ]
    citekeys = Citekeys(papers.lock, papers.entries, papers.pdfs)
    citekeys.reserve(taken)
    return citekeys


class _Run:
    """One run's papers directory and what it has added so far."""

    def __init__(self, papers: Papers, hashes: set[str], dry_run: bool) -> None:
        self.papers = papers
        self.summary = PdfSummary(dry_run=dry_run)
        self.texts: dict[str, str] = {}
        self._known = Known(papers.entries, papers.out)
        self._citekeys = _citekeys(papers, hashes)
        self.repaired = self._repair()

    def _repair(self) -> bool:
        """Restore the lock line of an entry whose run stopped before writing it."""
        lost = [
            entry.citekey
            for entry in self.papers.entries
            if not entry.owner
            and (record := self.papers.pdfs.get(entry.citekey)) is not None
            and record.source == LOCAL
            and record.holds(entry.pdf)
        ]
        for citekey in lost:
            self.papers.lock |= self._citekeys.claim(citekey)
        return bool(lost)

    def add(self, path: Path, found: Found) -> None:
        """Give the PDF an entry and copy it, unless it clashes."""
        entry = _entry(found)
        if reason := self._known.clash(entry, found.sha256):
            self.summary.skipped.append((path.name, reason))
            return
        citekey, line = self._citekeys.add(entry)
        if not self.summary.dry_run:
            dest = pdf_destination(self.papers.out, f"{citekey}.pdf")
            try:
                sha256 = save_local(LocalPdf(path, found.sha256), dest)
            except DownloadFailed as reason:
                self.summary.left_out.append((path.name, str(reason)))
                return
            self.papers.record_pdf(citekey, PdfRecord(LOCAL, sha256))
        self._known.add(citekey, entry, found.sha256)
        self.texts[citekey] = _render(citekey, entry)
        self.papers.lock |= line
        self.summary.added.append((path.name, citekey))
        if found.title_source != "metadata":
            self.summary.check.append((path.name, f"title from {found.title_source}"))


def import_pdfs(
    pdf_dir: Path, out: Path, *, dry_run: bool = False, timeout: float = DEFAULT_TIMEOUT
) -> PdfSummary:
    """Add an entry to `out` for each PDF of `pdf_dir` that clashes with none there.

    Asks no network. A PDF not read within `timeout` seconds is left out. A `dry_run`
    writes nothing. Raises ImportRefused, and WriteFailed when writing fails part way.
    """
    PdfFolder(pdf_dir, out)
    normalise.clear_hash_cache()
    papers = read_papers(out, CACHE)
    results = read_folder(pdf_dir, timeout=timeout)
    hashes = {found.sha256 for _, found in results if isinstance(found, Found)}
    try:
        run = _Run(papers, hashes, dry_run)
        for path, found in results:
            if isinstance(found, Found):
                run.add(path, found)
            else:
                run.summary.left_out.append((path.name, found))
        if (run.texts or run.repaired) and not dry_run:
            papers.write(run.texts)
    except OSError as error:
        raise write_failed(out, error) from error
    return run.summary
