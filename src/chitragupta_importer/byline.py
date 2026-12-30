"""The title, authors and year of a paper, for telling whether two records are the same one."""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from chitragupta_importer.latex import clean, decode, title_key
from chitragupta_importer.model import Item

_YEAR = re.compile(r"(?<!\d)\d{4}(?!\d)")
_AND = re.compile(r"\s+and\s+", re.IGNORECASE)
_JOINED_INITIAL = re.compile(r"\.(?=[^\W\d_])")
_NO_DECOMPOSITION = str.maketrans({"ø": "o", "đ": "d", "ł": "l", "ð": "d", "æ": "ae", "œ": "oe"})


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


def same_authors(ours: Iterable[str], theirs: Iterable[str], *, more: bool = False) -> bool:
    """Whether the names have the same surnames; with `more`, whether ours are among theirs."""
    our_names, their_names = sorted(map(surname, ours)), sorted(map(surname, theirs))
    if more:
        return bool(our_names) and set(our_names) <= set(their_names)
    return bool(our_names) and our_names == their_names


@dataclass(frozen=True)
class Byline:
    """A normalised title, the authors' names and a year; `more` for a list ending in `others`."""

    title: str
    authors: tuple[str, ...]
    year: str
    more: bool = False

    def agrees(self, other: "Byline") -> bool:
        """Whether title, year and authors are all known and the same."""
        if not (self.title and self.year) or (self.title, self.year) != (other.title, other.year):
            return False
        if other.more:
            return same_authors(other.authors, self.authors, more=True)
        return same_authors(self.authors, other.authors, more=self.more)


def _year(text: str) -> str:
    found = _YEAR.search(text)
    return found[0] if found else ""


def fields_year(fields: Mapping[str, str]) -> str:
    """The year of a BibTeX entry, from `year` or else `date`; "" for none."""
    return _year(fields.get("year", "") or fields.get("date", ""))


def fields_byline(fields: Mapping[str, str]) -> Byline:
    """The byline of a BibTeX entry."""
    author = fields.get("author", "")
    return Byline(
        title_key(fields.get("title", "")),
        author_names(author),
        fields_year(fields),
        author.split()[-1:] == ["others"],
    )


def item_byline(item: Item) -> Byline:
    """The byline of a reference manager's item."""
    authors = tuple(creator.last for creator in item.creators if creator.role == "author")
    return Byline(
        title_key(item.fields.get("title", "")), authors, _year(item.fields.get("date", ""))
    )
