"""The entries of the user's BibTeX file, reduced to what matching needs."""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

from chitragupta_importer.identity import arxiv_id
from chitragupta_importer.latex import clean, decode, title_key
from chitragupta_importer.normalise import normal_doi

_YEAR = re.compile(r"(?<!\d)\d{4}(?!\d)")
_AND = re.compile(r"\s+and\s+", re.IGNORECASE)
_JOINED_INITIAL = re.compile(r"\.(?=[^\W\d_])")
_DOI = re.compile(r"10\.\d{4,9}/\S+")
_DOI_LINK = re.compile(rf"doi\.org/({_DOI.pattern})", re.IGNORECASE)
_NO_DECOMPOSITION = str.maketrans({"ø": "o", "đ": "d", "ł": "l", "ð": "d", "æ": "ae", "œ": "oe"})


@dataclass(frozen=True)
class BibEntry:  # pylint: disable=too-many-instance-attributes
    """One entry; `fields` holds the values as written, the rest is plain text."""

    citekey: str
    entry_type: str
    fields: Mapping[str, str]
    title: str
    authors: tuple[str, ...]
    year: int | None
    doi: str
    arxiv: str

    @property
    def title_key(self) -> str:
        """The title for comparison."""
        return title_key(self.fields.get("title", ""))

    @property
    def more_authors(self) -> bool:
        """Whether the author list ends in `and others`."""
        return self.fields.get("author", "").split()[-1:] == ["others"]


def _spaced(name: str) -> str:
    """The name with a space for each tie (`K.~Aichernig`) and after an initial (`B.Aichernig`)."""
    return " ".join(_JOINED_INITIAL.sub(". ", name.replace("~", " ")).split())


def author_names(text: str) -> tuple[str, ...]:
    """The names of a BibTeX author list as `First Last`, without `others`."""
    names = []
    for name in _AND.split(clean(text)):
        last, comma, first = _spaced(decode(name)).partition(",")
        plain = f"{first.strip()} {last.strip()}" if comma else last.strip()
        if plain not in ("", "others"):
            names.append(plain)
    return tuple(names)


def surname(name: str) -> str:
    """The last word of a `First Last` or `Last, First` name, without case or accents."""
    last = _spaced(name).partition(",")[0]
    folded = unicodedata.normalize("NFKD", last.casefold().translate(_NO_DECOMPOSITION))
    words = "".join(c for c in folded if not unicodedata.combining(c)).split()
    return words[-1] if words else ""


def safe_doi(doi: str) -> str:
    """The DOI; "" for one that TeX would read a command in."""
    return "" if "\\" in doi or "^^" in doi else doi


def bib_doi(fields: Mapping[str, str]) -> str:
    """The DOI in the `doi` field, else in a doi.org `url`; "" for none or one holding a command."""
    own = _DOI.search(decode(clean(fields.get("doi", ""))))
    linked = _DOI_LINK.search(decode(clean(fields.get("url", ""))))
    found = own[0] if own else linked[1] if linked else ""
    return safe_doi(normal_doi(found))


def _arxiv(fields: Mapping[str, str]) -> str:
    texts = (decode(clean(fields.get(name, ""))) for name in ("eprint", "url", "doi", "journal"))
    return next((found for text in texts if (found := arxiv_id(text))), "")


def bib_entry(fields: Mapping[str, str]) -> BibEntry:
    """The BibEntry of a parsed entry (with `ID` and `ENTRYTYPE`)."""
    year = _YEAR.search(fields.get("year", "") or fields.get("date", ""))
    return BibEntry(
        citekey=fields["ID"],
        entry_type=fields["ENTRYTYPE"],
        fields=fields,
        title=decode(clean(fields.get("title", ""))),
        authors=author_names(fields.get("author", "")),
        year=int(year[0]) if year else None,
        doi=bib_doi(fields),
        arxiv=_arxiv(fields),
    )
