"""The fields a PDF's XMP metadata names. The XML is untrusted."""

import re
from xml.etree import ElementTree

from chitragupta_importer.latex import clean

_MAX_XML = 1_000_000
# XMP properties by local name; each counts only in its own namespace.
_DC = {"title": "title", "creator": "author", "publisher": "publisher"}
_PRISM = {
    "publicationName": "journal", "volume": "volume", "number": "number",
    "startingPage": "first", "endingPage": "last",
    "coverDate": "date", "publicationDate": "date",
}  # fmt: skip


def plain(text: str) -> str:
    """One line, without the braces and backslashes that LaTeX would act on."""
    # A backslash before a letter stays visible as `/`, to tell a Windows login apart.
    return clean(re.sub(r"\\(?=\w)", "/", text).translate(str.maketrans("", "", "{}\\")))


def _field(tag: str) -> str:
    """The field an XMP element or attribute fills, or ""."""
    space, _, local = tag.lstrip("{").rpartition("}")
    if local.lower() == "doi":
        return "doi"
    if "prismstandard" in space:
        return _PRISM.get(local, "")
    return _DC.get(local, "") if "purl.org/dc/" in space else ""


def _values(element: ElementTree.Element) -> list[str]:
    """The text of an XMP property: its list items, or else its own text."""
    items = [node for node in element.iter() if node.tag.endswith("}li")] or [element]
    return [value for item in items if (value := plain(item.text or ""))]


def _root(xml: str) -> ElementTree.Element | None:
    """The parsed packet; None for one too large, with a DTD or unreadable."""
    text = xml.strip("\ufeff \n\0")
    if len(text) > _MAX_XML or "<!DOCTYPE" in text or "<!ENTITY" in text:
        return None
    try:
        return ElementTree.fromstring(text)
    except (ElementTree.ParseError, ValueError):
        return None


def xmp_fields(xml: str) -> dict[str, list[str]]:
    """The values the XMP metadata gives for each field."""
    root = _root(xml)
    found: dict[str, list[str]] = {}
    tried: set[str] = set()
    for element in () if root is None else root.iter():
        for key, value in element.attrib.items():
            if (name := _field(key)) and (text := plain(value)):
                found.setdefault(name, [text])
        # Only the outermost: walking each of many nested ones takes quadratic time.
        if (name := _field(element.tag)) and name not in tried:
            if len(element) or (element.text or "").strip():
                tried.add(name)
            if values := _values(element):
                found[name] = values
    return found
