"""The citekey of each BibTeX entry: its own if it is safe, and never another paper's."""

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from chitragupta_importer.carried import ExistingEntry
from chitragupta_importer.citekeys import (
    BIB_PREFIX,
    MAX_FROZEN_LENGTH,
    RENAMED_PREFIX,
    citekey_problem,
    key_stem,
)
from chitragupta_importer.identity import Identifier, link_identifiers
from chitragupta_importer.model import Creator, Item
from chitragupta_importer.sources.bib.entries import BibEntry
from chitragupta_importer.sources.bib.match import Match
from chitragupta_importer.sources.bib.pdf_lock import PdfRecord

_BREAKS_BIBTEX = re.compile(r"[\s{},%#\"~=()'^$]")


@dataclass(frozen=True)
class Placement:
    """Where an entry goes: its citekey and the lock lines and rename that come with it.

    `known` says that the papers directory has this very paper already.
    """

    citekey: str
    lock: dict[str, str]
    known: bool = False
    renames: dict[str, str] = field(default_factory=dict)


def match_identifiers(match: Match) -> set[Identifier]:
    """Every identifier of the matched paper."""
    dois = {match.work.doi, match.entry.doi}
    found = link_identifiers(dois, match.arxiv)
    if not match.unknown:
        found.add(("openalex", match.work.id))
    if match.local is not None:
        found.add(("pdf", match.local.sha256))
    return found


def _new_pdf(match: Match, entry: ExistingEntry) -> bool:
    """Whether only the user's PDF of the entry has changed, given that both have one citekey."""
    dois = [
        {i for i in ids if i[0] == "doi"} for ids in (match_identifiers(match), entry.identifiers)
    ]
    return match.local is not None and entry.byline == match.entry.byline and not all(dois)


def _usable(citekey: str) -> bool:
    """Whether the user's citekey can stay as it is."""
    unsafe = citekey_problem(citekey) is not None or _BREAKS_BIBTEX.search(citekey)
    return not unsafe and citekey.isprintable() and len(citekey) <= MAX_FROZEN_LENGTH


def _file_name(citekey: str) -> str:
    """The citekey as a file system that ignores case and Unicode form compares it."""
    return unicodedata.normalize("NFC", citekey).casefold()


def entry_stem(entry: BibEntry) -> str:
    """The key rule's stem for the entry."""
    names = [name.rpartition(" ") for name in entry.authors[:1]]
    creators = tuple(Creator(last, first, not first, "author") for first, _, last in names)
    fields = {"title": entry.title, "date": str(entry.year or "")}
    return key_stem(Item("", "", fields, creators, (), (), ()))


class Citekeys:
    """Hands out citekeys, given what the papers directory holds."""

    def __init__(
        self,
        lock: Mapping[str, str],
        entries: Sequence[ExistingEntry],
        pdfs: Mapping[str, PdfRecord],
    ) -> None:
        self._lock = dict(lock)
        self._pdfs = pdfs
        self._entries = {entry.citekey: entry for entry in entries}
        self._used = {_file_name(key) for key in [*lock.values(), *self._entries]}

    def _shared(self, match: Match, entry: ExistingEntry) -> bool:
        identifiers = set(entry.identifiers)
        if entry.citekey in self._pdfs:
            identifiers.add(self._pdfs[entry.citekey].identifier)
        return bool(identifiers & match_identifiers(match))

    def same_paper(self, match: Match) -> ExistingEntry | None:
        """The bibliography's entry for the match's paper.

        It has the match's title and one of its identifiers, or a reference
        manager owns it and its title, authors and year are the match's.
        """
        titled = [e for e in self._entries.values() if e.title == match.entry.title_key]
        shared = [e for e in titled if self._shared(match, e)]
        byline = [e for e in titled if is_managed(e) and e.byline.agrees(match.entry.byline)]
        return next(iter(shared + byline), None)

    def same_title(self, match: Match) -> list[str]:
        """The citekeys of a reference manager's entries with the match's title."""
        title = match.entry.title_key
        return [e.citekey for e in self._entries.values() if e.title == title and is_managed(e)]

    def _own(self, match: Match) -> str | None:
        """The citekey the lock has for this very input entry, if it is still the same paper."""
        citekey = self._lock.get(f"{BIB_PREFIX}{match.entry.citekey}")
        if citekey is None:
            return None
        entry = self._entries.get(citekey)
        if entry is None:
            # Removed by hand: only the PDF lock can tell which paper it was.
            record = self._pdfs.get(citekey)
            same = record is not None and record.identifier in match_identifiers(match)
        else:
            same = self._shared(match, entry) or _new_pdf(match, entry)
        return citekey if same else None

    def _owner(self, key: str, citekey: str) -> str:
        """An unused item ID: the input's citekey if it can be one, else the new citekey."""
        owner = f"{BIB_PREFIX}{key}"
        if not key.isprintable() or owner in self._lock:
            owner = f"{BIB_PREFIX}{citekey}"
        while owner in self._lock:
            owner += "+"
        return owner

    def _free(self, stem: str) -> str:
        """`stem`, or with the lowest clash suffix that is free."""
        citekey, n = stem, 0
        while _file_name(citekey) in self._used:
            n += 1
            citekey = f"{stem}-{n}"
        return citekey

    def _claim(self, key: str, citekey: str) -> dict[str, str]:
        owner = self._owner(key, citekey)
        self._lock[owner] = citekey
        self._used.add(_file_name(citekey))
        return {owner: citekey}

    def reserve(self, citekeys: Iterable[str]) -> None:
        """Keep these from being given to a paper."""
        self._used |= {_file_name(citekey) for citekey in citekeys}

    def claim(self, citekey: str) -> dict[str, str]:
        """The lock line for an entry that has this citekey and none."""
        return self._claim(citekey, citekey)

    def add(self, entry: BibEntry) -> tuple[str, dict[str, str]]:
        """A new citekey by the key rule, and its lock line."""
        citekey = self._free(entry_stem(entry))
        return citekey, self._claim(citekey, citekey)

    def place(self, match: Match) -> Placement:
        """The match's citekey: the one its paper has, else its own, else a new one."""
        key = match.entry.citekey
        same = self.same_paper(match)
        known = same.citekey if same else self._own(match)
        if known is not None:
            owned = known in self._lock.values()
            return Placement(known, {} if owned else self._claim(key, known), known=True)
        if _usable(key):
            citekey = self._free(key)
            return Placement(citekey, self._claim(key, citekey))
        citekey = self._free(entry_stem(match.entry))
        lock = self._claim(key, citekey)
        if not key.isprintable() or _file_name(key) in self._used:
            return Placement(citekey, lock)
        self._used.add(_file_name(key))
        return Placement(citekey, lock | {f"{RENAMED_PREFIX}{key}": key}, renames={key: citekey})


def is_managed(entry: ExistingEntry) -> bool:
    """Whether a reference manager owns the entry."""
    return bool(entry.owner) and not entry.from_bib
