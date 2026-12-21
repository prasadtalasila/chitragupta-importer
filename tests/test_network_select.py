"""Tests for selecting the network within bounds."""

from chitragupta_importer.network.matching import MatchResult
from chitragupta_importer.network.select import Bounds, select
from chitragupta_importer.network.works import Work


def work(wid, refs=(), *, doi="", title="", count=0):
    return Work(wid, doi, title, None, "", (), count, None, (), None, "", "", "", tuple(refs))


def matches(**works):
    return MatchResult(works=dict(works))


def pool(*works):
    return {w.id: w for w in works}


def test_corpus_edges_direction():
    m = matches(a=work("W1", ["W2"]), b=work("W2"))
    sel = select(m, {}, {}, {}, Bounds())
    assert sel.edges == [("a", "b")]
    assert not sel.external


def test_min_links_per_side():
    m = matches(a=work("W1", ["X"]), b=work("W2", ["X"]), c=work("W3"))
    both = work("X", ["W1", "W3"])
    sel = select(m, {}, pool(both), pool(both), Bounds(min_links=3))
    assert not sel.external
    assert not sel.edges
    sel = select(m, {}, pool(both), pool(both), Bounds(min_links=2))
    assert list(sel.external) == ["X"]


def test_rank_more_links_beats_higher_count():
    m = matches(a=work("W1", ["X1", "X2"]), b=work("W2", ["X1"]))
    cited = pool(work("X1", count=1), work("X2", count=99))
    sel = select(m, {}, cited, {}, Bounds(max_cited=1, min_links=1))
    assert list(sel.external) == ["X1"]


def test_kept_node_keeps_edges_of_its_other_side():
    m = matches(
        a=work("W1", ["Y", "X"]),
        b=work("W2", ["X"]),
        c=work("W3", ["X"]),
        d=work("W4"),
        e=work("W5"),
    )
    y = work("Y", ["W1", "W2", "W3", "W4", "W5"])
    x = work("X", ["W4"])
    sel = select(m, {}, pool(x), pool(y, x), Bounds(max_cited=1, max_citing=1, min_links=3))
    assert set(sel.external) == {"X", "Y"}
    assert ("a", "Y") in sel.edges
    assert ("X", "d") in sel.edges


def test_rank_ties_by_global_count_then_id():
    m = matches(a=work("W1", ["X1", "X2", "X3"]))
    cited = pool(work("X1", count=5), work("X2", count=9), work("X3", count=5))
    sel = select(m, {}, cited, {}, Bounds(max_cited=2, min_links=1))
    assert set(sel.external) == {"X2", "X1"}


def test_alias_by_doi_moves_edges_to_corpus():
    m = matches(a=work("W1", ["W9"], doi="10.1/a"), b=work("W2", ["X"]))
    twin = work("W9", doi="10.1/a")
    twin2 = work("X", doi="10.1/a")
    citing = pool(work("Y", ["W9", "W2"]), twin2)
    sel = select(m, {}, pool(twin), citing, Bounds(min_links=1))
    assert list(sel.external) == ["Y"]
    assert sel.edges == [("Y", "a"), ("Y", "b"), ("b", "a")]


def test_paper_on_both_sides_is_one_node():
    m = matches(a=work("W1", ["X"]))
    both = work("X", ["W1"])
    sel = select(m, {}, pool(both), pool(both), Bounds(min_links=1))
    assert list(sel.external) == ["X"]
    assert sel.edges == [("X", "a"), ("a", "X")]


def test_maybe_corpus_flag():
    m = matches(a=work("W1", ["X", "N"]))
    x = work("X", title="Deep Learning")
    titles = {"z": "Deep learning", "k": "Deep Learning!", "q": "Other"}
    sel = select(m, titles, pool(x, work("N", title="Nothing")), {}, Bounds(min_links=1))
    assert sel.maybe_corpus == {"X": "k"}


def test_bounds_cut():
    m = matches(a=work("W1", ["X1", "X2"]), b=work("W2", ["X1", "X2"]))
    cited = pool(work("X1", count=1), work("X2", count=2))
    citing = pool(work("Y1", ["W1", "W2"], count=1), work("Y2", ["W1", "W2"], count=2))
    sel = select(m, {}, cited, citing, Bounds(max_cited=1, max_citing=1, min_links=2))
    assert set(sel.external) == {"X2", "Y2"}
    assert sel.edges == [("Y2", "a"), ("Y2", "b"), ("a", "X2"), ("b", "X2")]


def test_citing_work_that_is_corpus_is_skipped():
    m = matches(a=work("W1", ["W2"]), b=work("W2", ["W1"]))
    sel = select(m, {}, {}, pool(work("W2", ["W1"])), Bounds(min_links=1))
    assert not sel.external
    assert sel.edges == [("a", "b"), ("b", "a")]
