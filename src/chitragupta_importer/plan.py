"""What an import run writes into the papers directory, and the writing of it."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from chitragupta_importer.bibtex import render_entry
from chitragupta_importer.citekeys import BIB_PREFIX, format_citekey_lock
from chitragupta_importer.duplicates import format_merge_lock
from chitragupta_importer.inputs import ImportRefused, read_lock
from chitragupta_importer.model import Item
from chitragupta_importer.renames import format_renames_lock
from chitragupta_importer.slugs import CollectionRecord, format_collection_lock, slug_paths
from chitragupta_importer.sources.bib.pdf_lock import PdfRecord, format_pdf_lock, parse_pdf_lock
from chitragupta_importer.write import atomic_write, copy_pdf, first_outside

BIBLIOGRAPHY = "bibliography.bib"
CITEKEY_LOCK = "citekeys.lock"
COLLECTION_LOCK = "collections.lock"
RENAMES_LOCK = "renames.lock"
PDF_LOCK = "pdfs.lock"
MERGE_LOCK = "merges.lock"
FILES = "files"
OUTPUTS = (
    BIBLIOGRAPHY,
    CITEKEY_LOCK,
    COLLECTION_LOCK,
    RENAMES_LOCK,
    MERGE_LOCK,
    PDF_LOCK,
    FILES,
)


class WriteFailed(Exception):
    """An import run that failed while writing; the papers directory may be partly written."""


@dataclass(frozen=True)
class Plan:
    """Everything an import run writes, worked out before the first write.

    `pdfs` maps each PDF's destination to the main PDF it copies.
    `pdf_lock` is None when the PDF lock stays as it is.
    """

    pdfs: dict[Path, Path]
    bibliography: str
    citekey_lock: dict[str, str]
    collection_lock: dict[str, CollectionRecord]
    renames_lock: dict[str, str]
    merge_lock: frozenset[frozenset[str]] = frozenset()
    pdf_lock: dict[str, PdfRecord] | None = None


def check_contained(out_dir: Path, names: Iterable[str]) -> None:
    """Refuse when one of the `names` a run may write resolves outside `out_dir`."""
    outside = first_outside(out_dir, names)
    if outside is not None:
        raise ImportRefused(f"{outside}: resolves outside {out_dir}")


def pdf_destination(out_dir: Path, name: str) -> Path:
    """`out_dir/files/name`; ImportRefused if it resolves outside `out_dir/files`."""
    files = out_dir / FILES
    if first_outside(files, [name]) is not None:
        raise ImportRefused(f"{files / name}: PDF destination resolves outside {files}")
    return files / name


def kept_pdf_lock(out_dir: Path, plan: Plan) -> dict[str, PdfRecord] | None:
    """The PDF lock without its stale lines; None when it has none.

    A line is stale once its citekey is no longer a BibTeX entry's, unless the
    reference manager gives the very same PDF: the line then still tells a
    `bib` run which paper that is. A citekey not in the citekey lock is one a
    failed `bib` run will come back to.
    """
    records = read_lock(out_dir / PDF_LOCK, parse_pdf_lock)
    owners = {citekey: item_id for item_id, citekey in plan.citekey_lock.items()}
    sources = {dest.name: src for dest, src in plan.pdfs.items()}
    kept = {}
    for citekey, record in records.items():
        source = sources.get(f"{citekey}.pdf")
        from_bib = owners.get(citekey, BIB_PREFIX).startswith(BIB_PREFIX)
        if from_bib or (source is not None and record.holds(source)):
            kept[citekey] = record
    return None if kept == records else kept


def item_texts(
    items: Iterable[Item], citekeys: Mapping[str, str], records: Mapping[str, CollectionRecord]
) -> dict[str, str]:
    """Each item's rendered entry, by citekey."""
    paths = slug_paths(records)
    texts = {}
    for item in items:
        citekey = citekeys[item.item_id]
        item_paths = sorted(paths[c] for c in item.collection_ids if c in paths)
        texts[citekey] = render_entry(citekey, item, item_paths)
    return texts


def write_plan(out_dir: Path, plan: Plan) -> None:
    """Write PDFs and their lock, the merge and rename locks, the bibliography, the other locks.

    The merge and rename locks go first: a row ahead of its citekey lock is
    harmless, but one lost after it is never found again.
    """
    for dest, src in sorted(plan.pdfs.items()):
        copy_pdf(src, dest)
    if plan.pdf_lock is not None:
        atomic_write(out_dir / PDF_LOCK, format_pdf_lock(plan.pdf_lock))
    if plan.merge_lock:
        atomic_write(out_dir / MERGE_LOCK, format_merge_lock(plan.merge_lock))
    if plan.renames_lock:
        atomic_write(out_dir / RENAMES_LOCK, format_renames_lock(plan.renames_lock))
    atomic_write(out_dir / BIBLIOGRAPHY, plan.bibliography)
    atomic_write(out_dir / CITEKEY_LOCK, format_citekey_lock(plan.citekey_lock))
    atomic_write(out_dir / COLLECTION_LOCK, format_collection_lock(plan.collection_lock))


def write_failed(out_dir: Path, error: OSError) -> WriteFailed:
    """The WriteFailed for an `error` met while writing `out_dir`."""
    return WriteFailed(
        f"{error.filename or out_dir}: cannot write the papers directory"
        f" ({error.strerror or error})"
    )
