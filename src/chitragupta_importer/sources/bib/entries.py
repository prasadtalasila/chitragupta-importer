"""The entries of the user's BibTeX file, reduced to what matching needs."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property

from chitragupta_importer.byline import Byline, author_names, fields_byline, fields_year
from chitragupta_importer.identity import arxiv_id
from chitragupta_importer.latex import clean, decode
from chitragupta_importer.normalise import normal_doi

_DOI = re.compile(r"10\.\d{4,9}/\S+")
_DOI_LINK = re.compile(rf"doi\.org/({_DOI.pattern})", re.IGNORECASE)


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
        return self.byline.title

    @cached_property
    def byline(self) -> Byline:
        """The title, authors and year for comparison."""
        return fields_byline(self.fields)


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
    year = fields_year(fields)
    return BibEntry(
        citekey=fields["ID"],
        entry_type=fields["ENTRYTYPE"],
        fields=fields,
        title=decode(clean(fields.get("title", ""))),
        authors=author_names(fields.get("author", "")),
        year=int(year) if year else None,
        doi=bib_doi(fields),
        arxiv=_arxiv(fields),
    )
