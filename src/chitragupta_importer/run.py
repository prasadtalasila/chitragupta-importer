"""The import run: read a Zotero library and write the papers directory.

Everything that can refuse happens before the first write, so a refused import
run leaves the output directory as it was.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from chitragupta_importer import normalise
from chitragupta_importer.bibtex import render_bibliography, render_name_table
from chitragupta_importer.bootstrap import BootstrapResult
from chitragupta_importer.carried import (
    ExistingEntry,
    bib_entries,
    claims,
    hand_over,
    join_bootstrap,
)
from chitragupta_importer.citekeys import (
    assign_citekeys,
    citekey_problem,
    key_stem,
    parse_citekey_lock,
)
from chitragupta_importer.inputs import (
    DuplicatesFound,
    ImportRefused,
    check_bootstrap,
    check_renames,
    merged_library,
    read_lock,
    seed_lock,
)
from chitragupta_importer.model import Item, Library
from chitragupta_importer.pdfs import LeftOutReason, main_pdf
from chitragupta_importer.plan import (
    BIBLIOGRAPHY,
    CITEKEY_LOCK,
    COLLECTION_LOCK,
    FILES,
    MERGE_LOCK,
    OUTPUTS,
    RENAMES_LOCK,
    Plan,
    WriteFailed,
    check_contained,
    item_texts,
    pdf_destination,
    write_failed,
    write_plan,
)
from chitragupta_importer.renames import (
    RenameSources,
    parse_renames_lock,
    plan_renames,
    renames_block,
)
from chitragupta_importer.slugs import (
    CollectionRecord,
    name_table_rows,
    parse_collection_lock,
    update_collections,
)
from chitragupta_importer.summary import RunSummary, format_summary
from chitragupta_importer.write import unreferenced_files

__all__ = [
    "BIBLIOGRAPHY",
    "DuplicatesFound",
    "ImportRefused",
    "Plan",
    "RunSummary",
    "WriteFailed",
    "format_summary",
    "import_zotero",
    "pdf_destination",
    "plan_import",
]

_Included = dict[str, tuple[Item, Path]]
# The citekey lock to start from, and the bootstrap that made it.
_Seed = tuple[dict[str, str], BootstrapResult | None]
# The citekey lock, the collection lock and the rename lock.
_Locks = tuple[dict[str, str], dict[str, CollectionRecord], dict[str, str]]


@dataclass(frozen=True)
class _Input:
    """The merged library, the citekey lock to start from and the BibTeX entries to keep."""

    sources: RenameSources
    lock: dict[str, str]
    carried: list[ExistingEntry]
    taken_over: tuple[str, ...]


def _split(library: Library) -> tuple[_Included, dict[str, tuple[str, ...]]]:
    """Split the items into included (item ID -> item, main PDF) and left out by reason."""
    included: _Included = {}
    left_out: dict[str, list[str]] = {}
    for item in library.items:
        pdf = main_pdf(item)
        if isinstance(pdf, LeftOutReason):
            left_out.setdefault(str(pdf), []).append(item.item_id)
        else:
            included[item.item_id] = (item, pdf)
    ordered = [str(reason) for reason in LeftOutReason if str(reason) in left_out]
    return included, {reason: tuple(sorted(left_out[reason])) for reason in ordered}


def _check_citekeys(included: _Included, lock: Mapping[str, str]) -> None:
    """Refuse when an included item's citekey from the lock is not a safe citekey."""
    for item_id in sorted(included):
        problem = citekey_problem(lock[item_id])
        if problem is not None:
            raise ImportRefused(f"unsafe citekey {lock[item_id]!r} for item {item_id}: {problem}")


def _check_readable(included: _Included) -> None:
    """Refuse when an included item's main PDF cannot be opened for reading."""
    for item_id, (_, pdf) in sorted(included.items()):
        try:
            with pdf.open("rb"):
                pass
        except OSError as error:
            raise ImportRefused(
                f"{pdf}: cannot read the main PDF of item {item_id} ({error.strerror})"
            ) from error


def _bibliography(source: _Input, included: _Included, locks: _Locks, used: set[str]) -> str:
    """The name table, the `cg-renames` block, then every entry by citekey.

    Every item still in the library, and every carried entry, holds a live citekey.
    """
    citekeys, records, renames = locks
    owners = {entry.owner for entry in source.carried}
    live = {item.item_id for item in source.sources.library.items} | owners
    texts = item_texts([item for item, _ in included.values()], citekeys, records)
    texts |= {entry.citekey: entry.text for entry in source.carried}
    header = [
        render_name_table(name_table_rows(records, used)),
        renames_block(renames, citekeys, set(included) | owners, live),
    ]
    return render_bibliography(header, [texts[citekey] for citekey in sorted(texts)])


def _plan(out_dir: Path, source: _Input, included: _Included) -> tuple[Plan, RunSummary]:
    """The plan and summary for the merged library; the caller adds what was left out."""
    collection_lock = read_lock(out_dir / COLLECTION_LOCK, parse_collection_lock)
    renames = read_lock(out_dir / RENAMES_LOCK, parse_renames_lock)
    stems = {i: key_stem(item) for i, (item, _) in included.items()}
    lock, new_ids = assign_citekeys(stems, source.lock)
    lock, renames, added = plan_renames(renames, lock, stems, source.sources)
    _check_citekeys(included, lock)
    used = {c for item, _ in included.values() for c in item.collection_ids}
    records, changes = update_collections(collection_lock, source.sources.library.collections, used)
    pdfs = {pdf_destination(out_dir, f"{lock[i]}.pdf"): pdf for i, (_, pdf) in included.items()}
    bibliography = _bibliography(source, included, (lock, records, renames), used)
    kept = {p.name for p in pdfs} | {entry.pdf.name for entry in source.carried}
    return Plan(pdfs, bibliography, lock, records, renames), RunSummary(
        included=len(included),
        left_out={},
        new_citekeys=tuple(lock[item_id] for item_id in new_ids),
        collection_changes=tuple(changes),
        unreferenced=tuple(unreferenced_files(out_dir / FILES, kept)),
        skipped_libraries=source.sources.library.skipped_libraries,
        bootstrap=None,
        renames=tuple(added),
        carried=len(source.carried),
        taken_over=source.taken_over,
    )


def _join(
    out_dir: Path, seeded: dict[str, str], result: BootstrapResult | None, library: Library
) -> tuple[dict[str, str], list[ExistingEntry]]:
    """The lock to start from, joined with a BibTeX run's, and that run's entries."""
    lock = read_lock(out_dir / CITEKEY_LOCK, parse_citekey_lock)
    entries = bib_entries(out_dir / BIBLIOGRAPHY, lock, out_dir / FILES)
    if result is None:
        return seeded, entries
    items = {item.item_id: item for item in library.items}
    papers = {citekey: items[i] for i, citekey in result.lock.items()}
    papers |= {old: papers[new] for old, new in result.successors.items()}
    return join_bootstrap(lock, seeded, papers, entries), entries


def _input(out_dir: Path, seed: _Seed, sources: RenameSources, included: _Included) -> _Input:
    """The input once each included item has taken over the BibTeX entry for its paper."""
    try:
        lock, entries = _join(out_dir, *seed, sources.library)
        taken = claims([item for item, _ in included.values()], entries)
    except OSError as error:
        raise ImportRefused(f"{error.filename}: cannot read ({error.strerror})") from error
    lock, renames = hand_over(lock, taken)
    gone = {entry.citekey for entry in taken.values()}
    carried = [entry for entry in entries if entry.citekey not in gone]
    sources = replace(sources, successors={**sources.successors, **renames})
    return _Input(sources, lock, carried, tuple(sorted(gone)))


def plan_import(
    data_dir: Path, out_dir: Path, bootstrap_from: Path | None = None, merge: bool = False
) -> tuple[Plan, RunSummary]:
    """Everything an import run would write into `out_dir`, and its summary; writes nothing.

    Raises ImportRefused (DuplicatesFound included), UnknownSchema,
    UnreadableLibrary, BootstrapRefused or UnsafeCitekey.
    """
    normalise.clear_hash_cache()
    check_contained(out_dir, OUTPUTS)
    check_bootstrap(out_dir / CITEKEY_LOCK, bootstrap_from)
    check_renames(out_dir / CITEKEY_LOCK, out_dir / RENAMES_LOCK)
    merged = merged_library(data_dir, bootstrap_from, out_dir / MERGE_LOCK, merge)
    library, duplicates = merged.library, merged.duplicates
    seed = seed_lock(out_dir / CITEKEY_LOCK, library, bootstrap_from, merged.survivor_pdfs)
    included, left_out = _split(library)
    _check_readable(included)
    sources = RenameSources(library, duplicates, seed[1].successors if seed[1] else {})
    plan, summary = _plan(out_dir, _input(out_dir, seed, sources, included), included)
    summary = replace(summary, bootstrap=seed[1], duplicates=duplicates, left_out=left_out)
    return replace(plan, merge_lock=merged.ties), summary


def import_zotero(
    data_dir: Path,
    out_dir: Path,
    bootstrap_from: Path | None = None,
    *,
    merge_duplicates: bool = False,
    dry_run: bool = False,
) -> RunSummary:
    """Run one import of the Zotero library in `data_dir` into the papers directory `out_dir`.

    Duplicate groups refuse the import run unless `merge_duplicates`. A
    `dry_run` writes and creates nothing but refuses as a real run would.
    Raises what `plan_import` raises, before anything is written, and
    WriteFailed when writing fails part way.
    """
    plan, summary = plan_import(data_dir, out_dir, bootstrap_from, merge_duplicates)
    if dry_run:
        return replace(summary, dry_run=True)
    try:
        write_plan(out_dir, plan)
    except OSError as error:
        raise write_failed(out_dir, error) from error
    return summary
