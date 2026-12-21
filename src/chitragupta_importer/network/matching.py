"""Match corpus papers to OpenAlex works (ADR-0012)."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from chitragupta_importer.network.client import OpenAlexClient
from chitragupta_importer.network.corpus import Corpus, CorpusPaper
from chitragupta_importer.network.rules import candidate_agrees, same_title
from chitragupta_importer.network.works import Work

MAX_CANDIDATES = 3


@dataclass(frozen=True)
class Unmatched:
    """Why a corpus paper has no work, with the data the report shows."""

    reason: str
    missing: tuple[str, ...]
    candidates: tuple[str, ...] = ()
    holder: str = ""


@dataclass
class MatchResult:
    """The outcome of matching: works, how each was found, failures, new lock."""

    works: dict[str, Work] = field(default_factory=dict)
    how: dict[str, str] = field(default_factory=dict)
    unmatched: dict[str, Unmatched] = field(default_factory=dict)
    lock: dict[str, str] = field(default_factory=dict)
    rewrites: int = 0
    holders: dict[str, str] = field(default_factory=dict, repr=False)


def _claim(result: MatchResult, paper: CorpusPaper, work: Work, how: str) -> bool:
    """Give the work to the paper, or record `same-work` when another line holds it."""
    holder = result.holders.get(work.id, paper.citekey)
    if holder != paper.citekey:
        result.unmatched[paper.citekey] = Unmatched("same-work", paper.missing, holder=holder)
        return False
    result.holders[work.id] = paper.citekey
    result.works[paper.citekey] = work
    result.how[paper.citekey] = how
    return True


def _match_locked(paper: CorpusPaper, client: OpenAlexClient, result: MatchResult) -> None:
    """Resolve a pinned paper; rewrite its line when OpenAlex merged the work."""
    locked = result.lock[paper.citekey]
    work = client.work(locked)
    if work is None:
        result.unmatched[paper.citekey] = Unmatched("lock-id-gone", paper.missing)
    elif _claim(result, paper, work, "pinned") and work.id != locked:
        del result.holders[locked]
        result.lock[paper.citekey] = work.id
        result.rewrites += 1


def _fetch_by_id(paper: CorpusPaper, client: OpenAlexClient) -> tuple[Work | None, str, bool]:
    """The work a DOI or arXiv ID gives (title must agree), how, and any ID."""
    refs = (
        ("doi", paper.doi, f"doi:{paper.doi}"),
        ("arxiv", paper.arxiv, f"arxiv:{paper.arxiv}"),
    )
    had_id = False
    for how, value, ref in refs:
        if not value:
            continue
        had_id = True
        work = client.work(ref)
        if work is not None and same_title(paper.title, work.title):
            return work, how, had_id
    return None, "", had_id


def _search(paper: CorpusPaper, client: OpenAlexClient, had_id: bool, result: MatchResult) -> None:
    """Search by title; accept exactly one agreeing candidate."""
    key = paper.citekey
    if not (paper.title and paper.first_surname):
        result.unmatched[key] = Unmatched("missing-fields", paper.missing)
        return
    found = [w for w in client.search_title(paper.title) if candidate_agrees(paper, w)]
    if len(found) == 1:
        _claim_new(result, paper, found[0], "search")
    elif found:
        ids = tuple(w.id for w in found[:MAX_CANDIDATES])
        result.unmatched[key] = Unmatched("ambiguous", paper.missing, ids)
    else:
        reason = "id-not-found" if had_id else "no-match"
        result.unmatched[key] = Unmatched(reason, paper.missing)


def _claim_new(result: MatchResult, paper: CorpusPaper, work: Work, how: str) -> None:
    """Claim a new match and record it in the lock."""
    if _claim(result, paper, work, how):
        result.lock[paper.citekey] = work.id


def _match_new(paper: CorpusPaper, client: OpenAlexClient, result: MatchResult) -> None:
    work, how, had_id = _fetch_by_id(paper, client)
    if work is None:
        _search(paper, client, had_id, result)
    else:
        _claim_new(result, paper, work, how)


def match_corpus(corpus: Corpus, lock: Mapping[str, str], client: OpenAlexClient) -> MatchResult:
    """Match every corpus paper: locked ones first, then DOI, arXiv, search."""
    result = MatchResult(lock=dict(lock), holders={v: k for k, v in lock.items()})
    # A rename leaves the old line holding the live citekey's ID; the live one holds it.
    for paper in corpus.papers:
        if paper.citekey in lock:
            result.holders[lock[paper.citekey]] = paper.citekey
    for paper in corpus.papers:
        if paper.citekey in lock:
            _match_locked(paper, client, result)
    for paper in corpus.papers:
        if paper.citekey not in lock:
            _match_new(paper, client, result)
    return result
