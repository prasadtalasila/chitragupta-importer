"""Reading BibTeX text into plain entries and comments."""

from dataclasses import dataclass

import bibtexparser
from bibtexparser.library import Library
from bibtexparser.middlewares import RemoveEnclosingMiddleware
from bibtexparser.model import (
    Block,
    DuplicateBlockKeyBlock,
    DuplicateFieldKeyBlock,
    Entry,
    ExplicitComment,
)


@dataclass(frozen=True)
class ParsedBibtex:
    """The entries, as field name -> value with `ID` and `ENTRYTYPE`, and the `@comment` texts."""

    entries: list[dict[str, str]]
    comments: list[str]


def _entry(block: Block) -> Entry | None:
    """The block's entry, also when it repeats a citekey or a field; None for other blocks."""
    if isinstance(block, DuplicateBlockKeyBlock | DuplicateFieldKeyBlock):
        # bibtexparser sets these aside before it strips the braces of their values.
        library = Library([block.ignore_error_block])
        return next(iter(RemoveEnclosingMiddleware().transform(library).entries), None)
    return block if isinstance(block, Entry) else None


def _as_dict(entry: Entry) -> dict[str, str]:
    """The entry with lower-case field names; the first value of a repeated field wins."""
    fields = {"ID": entry.key, "ENTRYTYPE": entry.entry_type.lower()}
    for field in entry.fields:
        fields.setdefault(field.key.lower(), field.value)
    return fields


def parse_bibtex(text: str) -> ParsedBibtex:
    """Parse BibTeX text; entries sharing a citekey are all kept, in file order."""
    blocks = bibtexparser.parse_string(text).blocks
    return ParsedBibtex(
        entries=[_as_dict(entry) for entry in map(_entry, blocks) if entry is not None],
        comments=[block.comment for block in blocks if isinstance(block, ExplicitComment)],
    )
