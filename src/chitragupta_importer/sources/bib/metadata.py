"""An entry's fields: the user's own, kept only when safe, with gaps filled from OpenAlex."""

import re

from chitragupta_importer.bibtex import (
    FIELD_ORDER,
    MONTHS,
    encode_unpaired_braces,
    escape,
)
from chitragupta_importer.latex import clean, decode, escape_ampersands, is_safe
from chitragupta_importer.network.works import Work
from chitragupta_importer.sources.bib.entries import safe_doi
from chitragupta_importer.sources.bib.match import Match

_GENERATED = ("file", "cg-collections")
_FIELDS = (
    *(name for name in FIELD_ORDER if name not in _GENERATED),
    *("organization", "howpublished", "eprint", "archiveprefix", "oa_url", "pdf_url"),
)
# What differs between the versions of a paper, so is taken only from the one cited.
_OF_ONE_VERSION = ("volume", "number", "pages", "publisher", "journal")
_REPORTS = ("techreport", "report")
_FROM_OPENALEX = ("oa_url", "pdf_url")
_LINKS = ("url", "doi")
_TYPES = frozenset(
    "article book booklet collection conference inbook incollection inproceedings manual "
    "mastersthesis misc online patent phdthesis proceedings report software techreport thesis "
    "unpublished".split()
)
MAX_LENGTH = 2_000
_MAX_LENGTHS = {"abstract": 20_000, "author": 100_000}
_LINK = re.compile(r"https?://[^\s\\]+", re.IGNORECASE)


def _month(value: str) -> str:
    """The BibTeX month macro for a name, an abbreviation or a number; "" for anything else."""
    text = value.strip(" {}.").lower()
    if text.isascii() and text.isdigit():
        return MONTHS[int(text) - 1] if 1 <= int(text) <= 12 else ""
    names = "january february march april may june july august september october november december"
    full = {name for name in names.split() if len(text) >= 3 and name.startswith(text)}
    return full.pop()[:3] if full else ""


def _link(value: str) -> str:
    """The http(s) address the value holds, safe in braces; "" for any other."""
    address = decode(clean(value)).strip()
    if not _LINK.fullmatch(address):
        return ""
    return encode_unpaired_braces(address).replace("^", "%5E")


def _text(name: str, value: str, notes: list[str]) -> str:
    """The user's value if it is safe LaTeX, else its plain text, escaped."""
    if is_safe(value):
        return escape_ampersands(value)
    notes.append(f"{name}: written as plain text (unsafe LaTeX)")
    return escape(decode(value))


def _own_fields(match: Match, notes: list[str]) -> dict[str, str]:
    """The user's fields, by the allowlist; what is changed or dropped is noted."""
    fields = {}
    for name in _FIELDS:
        value = clean(match.entry.fields.get(name, ""))
        if not value or name in _FROM_OPENALEX or name in _LINKS:
            continue
        if len(value) > _MAX_LENGTHS.get(name, MAX_LENGTH):
            notes.append(
                f"{name}: dropped (over {_MAX_LENGTHS.get(name, MAX_LENGTH):,} characters)"
            )
        elif name != "month":
            fields[name] = _text(name, value, notes)
        elif _month(value):
            fields[name] = _month(value)
        else:
            notes.append("month: dropped (not a month)")
    return fields


def _pages(work: Work) -> str:
    first, last = work.biblio.get("first_page", ""), work.biblio.get("last_page", "")
    return f"{first}--{last}" if last not in ("", first) else first


def _openalex_fields(match: Match) -> dict[str, str]:
    """What OpenAlex can add to an entry of this type, escaped."""
    work = match.work
    found = {
        "title": work.title,
        "author": " and ".join(work.raw_authors),
        "year": str(work.year or ""),
        "volume": work.biblio.get("volume", ""),
        "number": work.biblio.get("issue", ""),
        "pages": _pages(work),
        "publisher": work.publisher,
    }
    if match.entry.entry_type == "article":
        found["journal"] = work.venue
    limits = {name: _MAX_LENGTHS.get(name, MAX_LENGTH) for name in found}
    plain = {name: clean(value) for name, value in found.items()}
    return {name: escape(v) for name, v in plain.items() if len(v) <= limits[name]}


def _is_version_cited(match: Match) -> bool:
    """Whether the work is the version the user cites: the same DOI, or year and kind agree."""
    entry, work = match.entry, match.work
    if entry.doi and entry.doi == work.doi:
        return True
    same_kind = (entry.entry_type in _REPORTS) == (work.work_type == "report")
    return same_kind and entry.year in (None, work.year)


def _version_note(match: Match, withheld: list[str]) -> str:
    """Which version was used, if the user should know; "" otherwise."""
    if not (match.other_versions or withheld):
        return ""
    work = match.work
    note = f"used the {work.year or 'undated'} version ({work.doi or work.id})"
    if match.other_versions:
        note = f"OpenAlex lists it more than once; {note}"
    if withheld:
        kind = work.work_type or "work"
        note += f"; {', '.join(withheld)} not filled in, since this {kind} is not the version cited"
    return note


def _links(match: Match, notes: list[str]) -> dict[str, str]:
    """The identifiers and addresses, from OpenAlex before the user's file."""
    own = match.entry.fields
    links = {
        "url": _link(own.get("url", "")),
        "doi": encode_unpaired_braces(safe_doi(clean(match.work.doi)) or match.entry.doi),
        "eprint": match.arxiv,
        "archiveprefix": "arXiv" if match.arxiv else "",
        "oa_url": _link(match.work.oa_url),
        "pdf_url": _link(match.work.pdf_url),
    }
    if own.get("url", "").strip() and not links["url"]:
        notes.append("url: dropped (not an http address)")
    return {name: value for name, value in links.items() if value and len(value) <= MAX_LENGTH}


def merged_fields(match: Match) -> tuple[dict[str, str], tuple[str, ...]]:
    """The entry's fields, ready to write, and notes on what was changed, is missing or differs."""
    notes: list[str] = []
    fields = _own_fields(match, notes)
    gaps = {n: v for n, v in _openalex_fields(match).items() if v and n not in fields}
    withheld = [] if _is_version_cited(match) else [n for n in _OF_ONE_VERSION if n in gaps]
    fields |= {name: value for name, value in gaps.items() if name not in withheld}
    fields |= _links(match, notes)
    if match.entry.entry_type in ("inproceedings", "incollection") and "booktitle" not in fields:
        notes.append("booktitle: missing")
    if version := _version_note(match, withheld):
        notes.append(version)
    return fields, tuple(notes)


def render(citekey: str, match: Match, fields: dict[str, str]) -> str:
    """The entry's BibTeX text: known fields in a fixed order, then the PDF's path."""
    entry_type = match.entry.entry_type
    lines = [f"@{entry_type if entry_type in _TYPES else 'misc'}{{{citekey},\n"]
    for name in _FIELDS:
        if fields.get(name):
            value = fields[name] if name == "month" else f"{{{fields[name]}}}"
            lines.append(f"\t{name} = {value},\n")
    lines.append(f"\tfile = {{Full Text PDF:files/{citekey}.pdf:application/pdf}},\n}}\n")
    return "".join(lines)
