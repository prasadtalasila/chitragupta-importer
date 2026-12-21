"""Rules deciding whether an OpenAlex work is the same paper as a corpus entry."""

import re
import unicodedata

from chitragupta_importer.network.corpus import CorpusPaper
from chitragupta_importer.network.works import Work
from chitragupta_importer.normalise import normal_title

_TEXT_COMMAND = re.compile(r"\\text[a-z]+")
_NON_WORD = re.compile(r"[\W_]+")
_FILLER = frozenset(
    "proceedings international conference symposium workshop journal "
    "transactions ieee acm of the on in and for".split()
)


def same_title(bib_title: str, work_title: str) -> bool:
    """Whether the titles agree once BibTeX escapes and punctuation are dropped."""
    wanted = normal_title(unicodedata.normalize("NFC", _TEXT_COMMAND.sub("", bib_title)))
    return bool(wanted) and wanted == normal_title(unicodedata.normalize("NFC", work_title))


def _plain(text: str) -> str:
    """Case-fold the text and drop its diacritics."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def surname(display_name: str) -> str:
    """The last word of the name, case-folded and without diacritics."""
    words = _plain(display_name).split()
    return words[-1] if words else ""


def _venue_words(venue: str) -> set[str]:
    words = _NON_WORD.sub(" ", _plain(venue)).split()
    return {w for w in words if not w.isdigit() and w not in _FILLER}


def venue_agrees(a: str, b: str) -> bool:
    """Whether at least half of the shorter venue's words are in the other."""
    words_a, words_b = _venue_words(a), _venue_words(b)
    if not (a and b and words_a and words_b):
        return True
    shorter, longer = sorted((words_a, words_b), key=len)
    return 2 * len(shorter & longer) >= len(shorter)


def _years_agree(paper: CorpusPaper, work: Work) -> bool:
    if paper.year is None or work.year is None:
        return False
    return abs(paper.year - work.year) <= 1


def candidate_agrees(paper: CorpusPaper, work: Work) -> bool:
    """Whether the work matches the paper on title, first author, year and venue."""
    if not work.authors or not same_title(paper.title, work.title):
        return False
    first = surname(paper.first_surname)
    return (
        bool(first)
        and first == surname(work.authors[0])
        and _years_agree(paper, work)
        and venue_agrees(paper.venue, work.venue)
    )
