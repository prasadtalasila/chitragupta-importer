"""The BibTeX import run: match, place, download, then write.

Everything that can refuse happens before the first download, except a
rejected key or a full disk. Each PDF is recorded as it arrives, so a run
that stops part way is resumed by running it again.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from chitragupta_importer import normalise
from chitragupta_importer.bibfile import ParsedBibtex
from chitragupta_importer.citekeys import citekey_problem
from chitragupta_importer.identity import Identifier
from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.network.client import OpenAlexClient, OpenAlexFailed
from chitragupta_importer.network.run import CACHE
from chitragupta_importer.plan import FILES, pdf_destination, write_failed
from chitragupta_importer.sources.bib.citekeys import (
    Citekeys,
    Placement,
    is_managed,
    match_identifiers,
)
from chitragupta_importer.sources.bib.download import REQUEST_INTERVAL
from chitragupta_importer.sources.bib.entries import bib_entry
from chitragupta_importer.sources.bib.finder import NoPdf, PdfFinder
from chitragupta_importer.sources.bib.local_pdf import PdfFolder
from chitragupta_importer.sources.bib.match import NO_MATCH, Match, match_with_pdf
from chitragupta_importer.sources.bib.metadata import merged_fields, render
from chitragupta_importer.sources.bib.papers import Papers, read_input, read_papers
from chitragupta_importer.sources.bib.pdf_lock import LOCAL
from chitragupta_importer.sources.bib.report import BibSummary, download_estimate, printable
from chitragupta_importer.write import unreferenced_files

KEPT = "kept"
Progress = Callable[[str], None]


@dataclass(frozen=True)
class Tools:
    """What a run needs from outside: OpenAlex, the PDF sources and a place for progress.

    `folder` holds the user's own PDFs, if there are any.
    """

    client: OpenAlexClient
    finder: PdfFinder
    progress: Progress
    folder: PdfFolder | None = None


@dataclass(frozen=True)
class _Placed:
    """A match with its citekey, its PDF's path and where that PDF is expected from."""

    match: Match
    placement: Placement
    dest: Path
    source: str = ""

    @property
    def key(self) -> str:
        """The citekey in the input."""
        return self.match.entry.citekey


def _matches(parsed: ParsedBibtex, tools: Tools, summary: BibSummary) -> list[Match]:
    """The matched entries; of two that are one paper, the first."""
    tools.progress(f"matching {len(parsed.entries)} entries with OpenAlex")
    matches: list[Match] = []
    holders: dict[tuple[str, Identifier], str] = {}
    for fields in parsed.entries:
        entry = bib_entry(fields)
        found = match_with_pdf(entry, tools.client, tools.folder, summary.notes)
        if found is None:
            summary.left_out.append((entry.citekey, NO_MATCH))
            continue
        identifiers = {(entry.title_key, i) for i in match_identifiers(found)}
        holder = next((holders[i] for i in sorted(identifiers) if i in holders), None)
        if holder is not None:
            summary.skipped.append((entry.citekey, f"same paper as {holder}"))
            continue
        holders |= dict.fromkeys(identifiers, entry.citekey)
        matches.append(found)
    return matches


def _place(matches: list[Match], papers: Papers, summary: BibSummary) -> list[_Placed]:
    """Give each match a citekey; a paper a reference manager gave already is skipped."""
    citekeys = Citekeys(papers.lock, papers.entries, papers.pdfs)
    placed: dict[str, _Placed] = {}
    for match in matches:
        key = match.entry.citekey
        same = citekeys.same_paper(match)
        if same is not None and is_managed(same):
            summary.skipped.append((key, f"already from the library, as {same.citekey}"))
            continue
        placement = citekeys.place(match)
        if placement.citekey in placed:
            holder = placed[placement.citekey].key
            summary.skipped.append((key, f"same paper as {holder}"))
            continue
        for other in citekeys.same_title(match):
            summary.notes.append(f"{key}: has the title of {other}, but no shared DOI or arXiv ID")
        dest = pdf_destination(papers.out, f"{placement.citekey}.pdf")
        placed[placement.citekey] = _Placed(match, placement, dest)
    return list(placed.values())


def _is_here(one: _Placed, papers: Papers) -> bool:
    """Whether an earlier run put the PDF of this very paper here and it is unchanged."""
    record = papers.pdfs.get(one.placement.citekey)
    if record is None or not record.holds(one.dest):
        return False
    if one.match.local is not None:
        return record.sha256 == one.match.local.sha256
    return one.placement.known or record.identifier in match_identifiers(one.match)


def _with_sources(
    placed: list[_Placed], papers: Papers, finder: PdfFinder, summary: BibSummary
) -> list[_Placed]:
    """Those with a PDF here or expected from a source; the others are left out."""
    finder.check_titles(one.match for one in placed if not _is_here(one, papers))
    found = []
    for one in placed:
        try:
            source = KEPT if _is_here(one, papers) else finder.expected(one.match)
        except NoPdf as reason:
            summary.left_out.append((one.key, str(reason)))
        else:
            found.append(_Placed(one.match, one.placement, one.dest, source))
    return found


def _download(
    placed: list[_Placed], papers: Papers, tools: Tools, summary: BibSummary
) -> list[_Placed]:
    """Copy or download what is not here yet; those that fail are left out."""
    wanted = [one.source for one in placed if one.source not in (KEPT, LOCAL)]
    if wanted:
        openalex = wanted.count("openalex")
        tools.progress(download_estimate(openalex, len(wanted) - openalex, REQUEST_INTERVAL))
    done = []
    number = 0
    for one in placed:
        source = one.source
        if source != KEPT:
            if source != LOCAL:
                number += 1
                tools.progress(f"[{number}/{len(wanted)}] {printable(one.key)}")
            try:
                record = tools.finder.fetch(one.match, one.dest)
            except NoPdf as reason:
                summary.left_out.append((one.key, str(reason)))
                continue
            papers.record_pdf(one.placement.citekey, record)
            source = record.source.partition(":")[0]
        done.append(_Placed(one.match, one.placement, one.dest, source))
    return done


def _citekey_notes(one: _Placed, summary: BibSummary) -> None:
    """Note each citekey that is not the input's, and whether drafts follow it."""
    for old, new in one.placement.renames.items():
        if citekey_problem(old) is None:
            summary.notes.append(f"renamed citekey: {old} -> {new}")
        else:
            summary.unwritten_renames[old] = new
    citekey = one.placement.citekey
    if citekey != one.key and not one.placement.renames and not one.placement.known:
        summary.notes.append(f"{one.key}: written as {citekey}, since another paper has its key")


def _entry_notes(one: _Placed, summary: BibSummary) -> None:
    """Note what the user should check about the paper and its PDF."""
    fields, work = one.match.entry.fields, one.match.work
    if one.match.other_versions:
        summary.notes.append(
            f"{one.key}: OpenAlex lists it more than once; used the {work.year} version"
            f" ({work.doi or work.id})"
        )
    if one.match.unknown:
        summary.notes.append(f"{one.key}: not in OpenAlex; only your own fields are used")
    if one.source == LOCAL and one.match.local is not None:
        summary.notes.append(f"{one.key}: check that {one.match.local.path.name} is this paper")
    if work.retracted:
        summary.notes.append(f"{one.key}: retracted, according to OpenAlex")
    if one.match.arxiv_from_bib:
        summary.notes.append(f"{one.key}: arXiv ID taken from the BibTeX file")
    if one.source == "arxiv" and (fields.get("journal") or fields.get("booktitle")):
        summary.notes.append(f"{one.key}: the PDF is the arXiv version; page numbers may differ")


def _texts(placed: list[_Placed], papers: Papers, summary: BibSummary) -> dict[str, str]:
    """The entries to write, by citekey; their lock lines and renames go to `papers`."""
    texts = {}
    for one in placed:
        fields, notes = merged_fields(one.match)
        texts[one.placement.citekey] = render(one.placement.citekey, one.match, fields)
        papers.lock |= one.placement.lock
        papers.renames |= one.placement.renames
        summary.sources.append((one.key, one.source))
        summary.notes += [f"{one.key}: {note}" for note in notes]
        _citekey_notes(one, summary)
        _entry_notes(one, summary)
    return texts


def import_bib(bib: Path, out: Path, tools: Tools, *, dry_run: bool = False) -> BibSummary:
    """Import the BibTeX file `bib` into the papers directory `out`.

    Adds and updates entries and never removes one. A `dry_run` asks OpenAlex
    and arXiv about the entries but downloads and writes nothing. Raises
    ImportRefused, and WriteFailed when writing fails part way.
    """
    normalise.clear_hash_cache()
    parsed = read_input(bib, out)
    papers = read_papers(out, CACHE)
    summary = BibSummary(dry_run=dry_run, counts=tools.client.counts)
    summary.notes += [f"{bib.name}: cannot read the block at line {n}" for n in parsed.failed]
    try:
        placed = _place(_matches(parsed, tools, summary), papers, summary)
        placed = _with_sources(placed, papers, tools.finder, summary)
        if not dry_run:
            placed = _download(placed, papers, tools, summary)
        texts = _texts(placed, papers, summary)
        if not dry_run:
            papers.write(texts)
    except OpenAlexFailed as error:
        raise ImportRefused(f"OpenAlex request failed: {error}; rerun to resume") from error
    except OSError as error:
        raise write_failed(out, error) from error
    kept = {f"{entry.citekey}.pdf" for entry in papers.entries} | {f"{key}.pdf" for key in texts}
    summary.unreferenced = tuple(unreferenced_files(out / FILES, kept))
    return summary
