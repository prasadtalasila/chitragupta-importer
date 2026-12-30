"""Reading BibTeX text into plain entries and comments."""

import re
from dataclasses import dataclass, field

import bibtexparser
from bibtexparser.library import Library
from bibtexparser.middlewares import RemoveEnclosingMiddleware
from bibtexparser.model import (
    Block,
    DuplicateBlockKeyBlock,
    DuplicateFieldKeyBlock,
    Entry,
    ExplicitComment,
    ParsingFailedBlock,
)

_ESCAPE = re.compile(r"\\(.)")


@dataclass(frozen=True)
class ParsedBibtex:
    """The entries, as field name -> value with `ID` and `ENTRYTYPE`, and the `@comment` texts.

    `texts` holds each entry as written, `others` every other block, and
    `failed` the line on which each unreadable block starts.
    """

    entries: list[dict[str, str]]
    comments: list[str]
    texts: list[str] = field(default_factory=list)
    others: list[str] = field(default_factory=list)
    failed: list[int] = field(default_factory=list)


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
    for item in entry.fields:
        fields.setdefault(item.key.lower(), item.value)
    return fields


def parse_bibtex(text: str) -> ParsedBibtex:
    """Parse BibTeX text; entries sharing a citekey are all kept, in file order."""
    blocks = bibtexparser.parse_string(text).blocks
    entries = [(block, entry) for block in blocks if (entry := _entry(block)) is not None]
    rest = [block for block in blocks if _entry(block) is None]
    return ParsedBibtex(
        entries=[_as_dict(entry) for _, entry in entries],
        comments=[block.comment for block in blocks if isinstance(block, ExplicitComment)],
        texts=[block.raw for block, _ in entries],
        others=[block.raw for block in rest if not isinstance(block, ParsingFailedBlock)],
        failed=[block.start_line + 1 for block in rest if isinstance(block, ParsingFailedBlock)],
    )


def _split_unescaped(text: str, separator: str) -> list[str]:
    """Split on `separator` not preceded by a backslash; escapes are kept."""
    return re.split(rf"(?<!\\){re.escape(separator)}", text)


def file_parts(value: str) -> list[list[str]]:
    """The files of a `file` field (`desc:path:mime;...`), each as its unescaped pieces."""
    return [
        [_ESCAPE.sub(r"\1", piece) for piece in _split_unescaped(part, ":")]
        for part in _split_unescaped(value, ";")
    ]
