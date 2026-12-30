"""A PDF's entry fields, from its XMP metadata, then its own metadata, then page 1."""

import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from chitragupta_importer.sources.bib.entries import safe_doi
from chitragupta_importer.sources.pdf.xmp import plain, xmp_fields

_JUNK_TITLE = re.compile(
    r"^(untitled|microsoft \w+ -|slide \d|powerpoint|document\d*$)|^[\W\d_]*$"
    r"|\.(docx?|pptx?|xlsx?|pdf|tex|dvi|indd|qxd|ps|rtf|odt|txt|html?)$",
    re.I,
)
_JUNK_AUTHOR = re.compile(r"^(admin\w*|user|owner|author|unknown|windows user)?$|[\\/@]", re.I)
_DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>{}\\]+")
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
_MAX_TITLE = 200


@dataclass(frozen=True)
class PdfFields:
    """The entry's fields, and whether the title is from `metadata`, `page` or `file name`."""

    fields: dict[str, str]
    title_source: str


def _largest_text(page: pymupdf.Page) -> str:
    """The text set in the largest font on the page."""
    # The text flags leave images undecoded.
    spans = [
        (round(span["size"]), span["text"])
        for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]
        for line in block.get("lines", ())
        if line["dir"][0] > 0.99  # not a margin stamp set sideways
        for span in line["spans"]
        if sum(char.isalpha() for char in span["text"]) > 1
    ]
    largest = max((size for size, _ in spans), default=0)
    return plain(" ".join(text for size, text in spans if size == largest))


def _title(
    meta: dict, xmp: dict[str, list[str]], page: pymupdf.Page | None, stem: str
) -> tuple[str, str]:
    """The title and where it comes from."""
    for own in (xmp.get("title", [""])[0], plain(meta.get("title") or "")):
        if not _JUNK_TITLE.search(own):
            return own, "metadata"
    if page is not None and not _JUNK_TITLE.search(found := _largest_text(page)):
        return found, "page"
    return plain(stem.replace("_", " ")) or "Untitled", "file name"


def authors(text: str) -> str:
    """The names joined by `and`; a comma separates names only between full names."""
    names = []
    for piece in re.split(r"\s*(?:;|&|\band\b)\s*", text):
        parts = [part.strip() for part in piece.split(",") if part.strip()]
        if all(" " in part for part in parts) or len(parts) % 2:
            names += parts
        else:  # `Last, First` pairs
            names += [f"{a}, {b}" for a, b in zip(parts[::2], parts[1::2], strict=True)]
    return " and ".join(name for name in names if name)


def _byline(meta: dict, xmp: dict[str, list[str]]) -> dict[str, str]:
    """The authors and year: XMP's, else the PDF's own, the year being its creation date."""
    fields = {}
    names = [name for name in xmp.get("author", []) if not _JUNK_AUTHOR.search(name)]
    own = plain(meta.get("author") or "")
    if len(names) > 1:
        fields["author"] = " and ".join(names)
    elif names or not _JUNK_AUTHOR.search(own):
        fields["author"] = authors(names[0] if names else own)
    date = xmp.get("date", [""])[0] or (meta.get("creationDate") or "")[2:6]
    if year := _YEAR.search(date):
        fields["year"] = year[0]
    return fields


def _publication(xmp: dict[str, list[str]]) -> dict[str, str]:
    """The journal, volume, number, publisher and pages that XMP names."""
    names = ("journal", "volume", "number", "publisher")
    fields = {name: xmp[name][0] for name in names if name in xmp}
    if "first" in xmp:
        ends = [xmp["first"][0], *xmp.get("last", [])[:1]]
        fields["pages"] = "--".join(dict.fromkeys(ends))
    return fields


def _doi(xmp: dict[str, list[str]], page: pymupdf.Page | None) -> str:
    """The DOI XMP names, else the first one on page 1."""
    found = _DOI.search(xmp.get("doi", [""])[0])
    if found is None and page is not None:
        found = _DOI.search(page.get_text())
    return safe_doi(plain(found[0].rstrip(".,;:)]"))) if found else ""


def describe(pdf: Path) -> PdfFields:
    """Read the PDF's metadata and first page; RuntimeError when MuPDF cannot open it."""
    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(pdf) as doc:
        locked = doc.needs_pass
        meta = {} if locked else doc.metadata  # pylint: disable=no-member
        xmp = {} if locked else xmp_fields(doc.get_xml_metadata())
        page = doc[0] if not locked and doc.page_count else None
        title, source = _title(meta, xmp, page, pdf.stem)
        fields = {"title": title[:_MAX_TITLE], **_byline(meta, xmp), **_publication(xmp)}
        if doi := _doi(xmp, page):
            fields["doi"] = doi
    return PdfFields(fields, source)
