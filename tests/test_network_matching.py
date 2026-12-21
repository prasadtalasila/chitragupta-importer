"""Tests for matching corpus papers to OpenAlex works."""

from dataclasses import replace

from chitragupta_importer.network.corpus import Corpus, CorpusPaper
from chitragupta_importer.network.lock import format_openalex_lock, parse_openalex_lock
from chitragupta_importer.network.matching import match_corpus
from chitragupta_importer.network.works import Work


def paper(citekey: str, **changes) -> CorpusPaper:
    base = CorpusPaper(
        citekey=citekey,
        doi="",
        arxiv="",
        title=f"Title {citekey}",
        first_surname="berg",
        year=2020,
        venue="",
        missing=("doi",),
    )
    return replace(base, **changes)


def work(wid: str, title: str = "") -> Work:
    return Work(
        id=wid,
        doi="",
        title=title,
        year=2020,
        venue="",
        authors=("Jan Berg",),
        cited_by_count=None,
        fwci=None,
        counts_by_year=(),
        retracted=None,
        work_type="",
        subfield="",
        oa_url="",
        referenced_works=(),
    )


class Stub:
    """An in-memory client: refs and titles map to works."""

    def __init__(self, works=None, searches=None):
        self.works = works or {}
        self.searches = searches or {}
        self.requested = []

    def work(self, ref):
        self.requested.append(ref)
        return self.works.get(ref)

    def search_title(self, title):
        return self.searches.get(title, [])


def run(papers, lock=None, **stub):
    return run_with(Stub(**stub), papers, lock)[0]


def run_with(client, papers, lock=None):
    corpus = Corpus(tuple(papers), {}, "")
    return match_corpus(corpus, lock or {}, client), client


def assert_lock_reparses(result):
    parse_openalex_lock(format_openalex_lock(result.lock))


def test_lock_wins_over_new_match():
    result = run(
        [paper("a", doi="10.1/x"), paper("b")],
        {"b": "W1"},
        works={"W1": work("W1", "Title b"), "doi:10.1/x": work("W1", "Title a")},
    )
    assert result.how == {"b": "pinned"}
    assert result.unmatched["a"].reason == "same-work"
    assert result.unmatched["a"].holder == "b"
    assert result.unmatched["a"].missing == ("doi",)


def test_merged_lock_id_is_rewritten():
    result = run([paper("a")], {"a": "W1"}, works={"W1": work("W9")})
    assert result.lock == {"a": "W9"}
    assert result.rewrites == 1
    assert result.works["a"].id == "W9"
    assert result.how == {"a": "pinned"}


def test_lock_id_gone():
    result, client = run_with(Stub(), [paper("a")], {"a": "W1", "gone": "W2"})
    assert client.requested == ["W1"]
    assert result.unmatched["a"].reason == "lock-id-gone"
    assert result.lock == {"a": "W1", "gone": "W2"}


def test_second_locked_paper_on_same_work_is_unmatched():
    both = {"W1": work("W1"), "W2": work("W1")}
    result = run([paper("a"), paper("b")], {"a": "W1", "b": "W2"}, works=both)
    assert result.unmatched["b"].holder == "a"
    assert result.lock == {"a": "W1", "b": "W2"}
    assert result.rewrites == 0


def test_doi_title_mismatch_falls_through_to_search():
    result = run(
        [paper("a", doi="10.1/x")],
        works={"doi:10.1/x": work("W1", "Other")},
        searches={"Title a": [work("W2", "Title a")]},
    )
    assert result.how == {"a": "search"}
    assert result.lock == {"a": "W2"}


def test_arxiv_used_without_doi():
    result = run([paper("a", arxiv="2001.1")], works={"arxiv:2001.1": work("W3", "Title a")})
    assert result.how == {"a": "arxiv"}


def test_doi_used_first():
    result = run(
        [paper("a", doi="10.1/x", arxiv="2001.1")],
        works={"doi:10.1/x": work("W1", "Title a")},
    )
    assert result.how == {"a": "doi"}


def test_search_only_without_ids():
    result = run([paper("a")], searches={"Title a": [work("W4", "Title a")]})
    assert result.how == {"a": "search"}


def test_ambiguous_lists_three_candidates():
    found = [work(f"W{i}", "Title a") for i in range(1, 5)]
    result = run([paper("a")], searches={"Title a": found})
    assert result.unmatched["a"].reason == "ambiguous"
    assert result.unmatched["a"].candidates == ("W1", "W2", "W3")


def test_missing_fields_without_title():
    result = run([paper("a", title=""), paper("b", first_surname="")])
    assert result.unmatched["a"].reason == "missing-fields"
    assert result.unmatched["b"].reason == "missing-fields"


def test_id_not_found_vs_no_match():
    result = run([paper("a", doi="10.1/x"), paper("b")])
    assert result.unmatched["a"].reason == "id-not-found"
    assert result.unmatched["b"].reason == "no-match"


def test_same_work_between_new_matches_first_citekey_wins():
    shared = work("W1", "Title a")
    result = run(
        [paper("a", title="Title a"), paper("b", title="Title a")],
        searches={"Title a": [shared]},
    )
    assert "a" in result.works
    assert result.unmatched["b"].reason == "same-work"
    assert result.unmatched["b"].holder == "a"


def test_dormant_lock_line_is_not_fetched():
    _, client = run_with(Stub(works={"W1": work("W1")}), [paper("a")], {"a": "W1", "z": "W5"})
    assert client.requested == ["W1"]


def test_new_match_onto_dormant_lock_id_is_same_work():
    result = run(
        [paper("a", doi="10.1/x")],
        {"z": "W1"},
        works={"doi:10.1/x": work("W1", "Title a")},
    )
    assert result.unmatched["a"].reason == "same-work"
    assert result.unmatched["a"].holder == "z"
    assert result.lock == {"z": "W1"}
    assert_lock_reparses(result)


def test_rewrite_onto_id_held_by_corpus_paper_is_refused():
    result = run(
        [paper("a"), paper("b")],
        {"a": "W1", "b": "W9"},
        works={"W1": work("W9"), "W9": work("W9")},
    )
    assert result.unmatched["a"].holder == "b"
    assert result.lock == {"a": "W1", "b": "W9"}
    assert result.rewrites == 0
    assert "a" not in result.works
    assert_lock_reparses(result)


def test_live_citekey_holds_its_id_over_a_later_renamed_line():
    result = run([paper("aaa")], {"aaa": "W1", "zzz": "W1"}, works={"W1": work("W1")})
    assert result.how == {"aaa": "pinned"}
    assert not result.unmatched


def test_rewrite_onto_id_held_by_dormant_line_is_refused():
    result = run([paper("a")], {"a": "W1", "z": "W9"}, works={"W1": work("W9")})
    assert result.unmatched["a"].reason == "same-work"
    assert result.unmatched["a"].holder == "z"
    assert result.lock == {"a": "W1", "z": "W9"}
    assert result.rewrites == 0
    assert_lock_reparses(result)
