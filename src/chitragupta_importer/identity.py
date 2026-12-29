"""Whether an item and an entry are the same paper: same title, and a shared identifier."""

import re
from collections.abc import Mapping
from pathlib import Path

from chitragupta_importer.latex import decode, title_key
from chitragupta_importer.model import Item
from chitragupta_importer.normalise import hash_file, item_dois, item_pdf_hashes, normal_doi

Identifier = tuple[str, str]

ARXIV_ID = r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})"
_BARE_ARXIV = re.compile(rf"({ARXIV_ID})(?:v\d+)?")
_ARXIV_MENTION = re.compile(
    rf"(?i:arxiv\.org/(?:abs|pdf)/|arxiv:\s*|10\.48550/arxiv\.)({ARXIV_ID})(?:v\d+)?(?!\d)"
)


def arxiv_id(text: str) -> str:
    """The arXiv ID, without its version, that the text is or mentions; "" for none."""
    found = _BARE_ARXIV.fullmatch(text.strip()) or _ARXIV_MENTION.search(text)
    return found[1] if found else ""


def link_identifiers(dois: set[str], *texts: str) -> set[Identifier]:
    """The identifiers of a paper with these normalised DOIs, and texts naming an arXiv ID."""
    ids = {arxiv_id(text) for text in [*dois, *texts]}
    return {("doi", doi) for doi in dois - {""}} | {("arxiv", i) for i in ids - {""}}


def entry_identifiers(fields: Mapping[str, str], pdf: Path) -> set[Identifier]:
    """The identifiers of a bibliography entry, whose PDF is at `pdf` if it exists."""
    links = [decode(fields.get(name, "")) for name in ("eprint", "url")]
    found = link_identifiers({normal_doi(decode(fields.get("doi", "")))}, *links)
    return found | ({("pdf", hash_file(pdf))} if pdf.is_file() else set())


def item_identifiers(item: Item) -> set[Identifier]:
    """The identifiers of a reference manager's item, its PDFs included."""
    links = [item.fields.get(name, "") for name in ("url", "extra")]
    return link_identifiers(item_dois(item), *links) | {("pdf", h) for h in item_pdf_hashes(item)}


def item_title(item: Item) -> str:
    """The item's title for comparison with an entry's."""
    return title_key(item.fields.get("title", ""))
