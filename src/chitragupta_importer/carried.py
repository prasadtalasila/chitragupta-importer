"""Entries one source leaves in the bibliography for the other (`bib:` and the rest).

The citekey lock's item ID says which source an entry belongs to. A run writes
its own source's entries and carries the others over as they stand.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from chitragupta_importer.bibfile import ParsedBibtex, parse_bibtex
from chitragupta_importer.byline import Byline, fields_byline, item_byline
from chitragupta_importer.citekeys import BIB_PREFIX, DROPPED_PREFIX, RENAMED_PREFIX
from chitragupta_importer.identity import (
    Identifier,
    entry_identifiers,
    item_identifiers,
    item_title,
)
from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.latex import title_key
from chitragupta_importer.model import Item


@dataclass(frozen=True)
class ExistingEntry:
    """One entry of the bibliography as it stands; `owner` is its item ID, or ""."""

    citekey: str
    owner: str
    text: str
    fields: Mapping[str, str]
    pdf: Path

    @cached_property
    def title(self) -> str:
        """The title for comparison."""
        return title_key(self.fields.get("title", ""))

    @cached_property
    def identifiers(self) -> set[Identifier]:
        """The entry's DOI, arXiv ID and PDF hash."""
        return entry_identifiers(self.fields, self.pdf)

    @cached_property
    def byline(self) -> Byline:
        """The title, authors and year for comparison."""
        return fields_byline(self.fields)

    @property
    def from_bib(self) -> bool:
        """Whether a BibTeX file, not a reference manager, gave this entry."""
        return self.owner.startswith(BIB_PREFIX)


def read_bibliography(path: Path) -> ParsedBibtex:
    """The bibliography at `path`; refused when any of it cannot be carried over."""
    try:
        parsed = parse_bibtex(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise ImportRefused(f"{path}: cannot read the bibliography ({error})") from error
    if parsed.failed:
        lines = ", ".join(map(str, parsed.failed))
        raise ImportRefused(f"{path}: cannot parse the block at line {lines}")
    counts = Counter(entry["ID"] for entry in parsed.entries)
    repeated = sorted(citekey for citekey, count in counts.items() if count > 1)
    if repeated:
        raise ImportRefused(f"{path}: citekey used twice: {', '.join(repeated)}")
    return parsed


def existing_entries(
    parsed: ParsedBibtex, lock: Mapping[str, str], files: Path
) -> list[ExistingEntry]:
    """Every entry of the parsed bibliography, with its owner from the citekey lock."""
    owners = {citekey: item_id for item_id, citekey in lock.items()}
    return [
        ExistingEntry(e["ID"], owners.get(e["ID"], ""), f"{text}\n", e, files / f"{e['ID']}.pdf")
        for e, text in zip(parsed.entries, parsed.texts, strict=True)
    ]


def bib_entries(path: Path, lock: Mapping[str, str], files: Path) -> list[ExistingEntry]:
    """The entries from BibTeX files; reads nothing when the lock has no `bib:` ID."""
    if not any(item_id.startswith(BIB_PREFIX) for item_id in lock):
        return []
    return [e for e in existing_entries(read_bibliography(path), lock, files) if e.from_bib]


def _share_identifier(item: Item, entry: ExistingEntry) -> bool:
    """Whether the item and the entry have one title and share an identifier."""
    same_title = bool(entry.title) and item_title(item) == entry.title
    return same_title and bool(item_identifiers(item) & entry.identifiers)


def _share_byline(item: Item, entry: ExistingEntry) -> bool:
    """Whether the item and the entry have the same title, authors and year."""
    return entry.byline.agrees(item_byline(item))


def same_paper(item: Item, entry: ExistingEntry) -> bool:
    """Whether the item and the entry are the same paper, by either rule."""
    return _share_identifier(item, entry) or _share_byline(item, entry)


def claims(items: Iterable[Item], entries: Iterable[ExistingEntry]) -> dict[str, ExistingEntry]:
    """The BibTeX entry each item replaces: item ID -> entry, each entry at most once.

    Every shared identifier counts before any shared byline.
    """
    left = {entry.citekey: entry for entry in entries}
    claimed: dict[str, ExistingEntry] = {}
    ordered = sorted(items, key=lambda i: i.item_id)
    for same in (_share_identifier, _share_byline):
        for item in ordered:
            found = next((e for e in left.values() if same(item, e)), None)
            if found is not None and item.item_id not in claimed:
                claimed[item.item_id] = left.pop(found.citekey)
    return claimed


def hand_over(
    lock: Mapping[str, str], claimed: Mapping[str, ExistingEntry]
) -> tuple[dict[str, str], dict[str, str]]:
    """The citekey lock after each claim, and the renames it makes.

    A new item takes over the entry's citekey. An item that has one already
    keeps it, and the entry's becomes a rename to it.
    """
    updated = dict(lock)
    renames = {}
    for item_id, entry in claimed.items():
        del updated[entry.owner]
        if item_id in updated:
            updated[f"{RENAMED_PREFIX}{entry.citekey}"] = entry.citekey
            renames[entry.citekey] = updated[item_id]
        else:
            updated[item_id] = entry.citekey
    return updated, renames


def join_bootstrap(
    lock: Mapping[str, str],
    seeded: Mapping[str, str],
    papers: Mapping[str, Item],
    entries: Iterable[ExistingEntry],
) -> dict[str, str]:
    """The bootstrap's `seeded` lock added to a `lock` that holds BibTeX entries.

    `papers` maps each seeded citekey to its item. A citekey held for the
    same paper is left to `claims`; for any other paper the run is refused.
    """
    holders = {citekey: item_id for item_id, citekey in lock.items()}
    by_owner = {entry.owner: entry for entry in entries}
    joined = dict(lock)
    for item_id, citekey in seeded.items():
        holder = holders.get(citekey)
        if holder is None:
            joined[item_id] = citekey
        elif not (_reserved(item_id) and _reserved(holder)):
            entry = by_owner.get(holder)
            if entry is None or not same_paper(papers[citekey], entry):
                raise ImportRefused(
                    f"citekey {citekey!r} of the existing bibliography is held by {holder},"
                    " which is not the same paper"
                )
    return joined


def _reserved(item_id: str) -> bool:
    return item_id.startswith((DROPPED_PREFIX, RENAMED_PREFIX))
