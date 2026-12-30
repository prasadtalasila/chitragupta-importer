"""The places reserved for the newest citing papers."""

from dataclasses import replace

from test_network_select import matches, pool, work

from chitragupta_importer.network.select import Bounds, select


def dated(wid, year, refs=("W1",), *, count=0):
    """A work published in `year`."""
    return replace(work(wid, refs, count=count), year=year)


def newest_ids(newest, citing=(), *, limit=2, min_links=1):
    """The IDs kept as newest when one place is open to the most cited."""
    m = matches(a=work("W1"), b=work("W2"))
    bounds = Bounds(max_citing=1, min_links=min_links, max_newest_citing=limit)
    return select(m, {}, {}, pool(*citing), bounds, newest=pool(*newest)).newest


def test_newest_never_push_out_the_most_cited():
    m = matches(a=work("W1"), b=work("W2"))
    old, new = dated("Y1", 2015, count=900), dated("Y2", 2026, ("W1", "W2"))
    bounds = Bounds(max_citing=1, min_links=1, max_newest_citing=1)
    sel = select(m, {}, {}, pool(old), bounds, newest=pool(new))
    assert set(sel.external) == {"Y1", "Y2"}
    assert sel.newest == ("Y2",)
    assert sel.edges == [("Y1", "a"), ("Y2", "a"), ("Y2", "b")]


def test_newest_ranked_by_year_then_citations_then_id():
    works = [
        dated("Y1", None, count=99),
        dated("Y2", 2025, ("W1", "W2"), count=50),
        dated("Y3", 2026, ("W1", "W2"), count=1),
        dated("Y5", 2026, count=3),
        dated("Y4", 2026, count=3),
    ]
    assert newest_ids(works, limit=5) == ("Y4", "Y5", "Y3", "Y2", "Y1")


def test_duplicates_are_skipped_while_filling_the_places():
    kept = dated("Y1", 2026, count=9)
    works = [kept, dated("Y2", 2025), dated("Y3", 2024), dated("Y4", 2023)]
    assert newest_ids(works, [kept]) == ("Y2", "Y3")


def test_newest_need_min_links():
    works = [dated("Y1", 2026), dated("Y2", 2020, ("W1", "W2"))]
    assert newest_ids(works, min_links=2) == ("Y2",)


def test_newest_corpus_paper_is_skipped():
    assert not newest_ids([dated("W2", 2026)])


def test_paper_kept_as_cited_is_not_newest():
    m = matches(a=work("W1", ["X"]))
    x = dated("X", 2026)
    sel = select(m, {}, pool(x), {}, Bounds(min_links=1), newest=pool(x))
    assert list(sel.external) == ["X"]
    assert not sel.newest
    assert sel.edges == [("X", "a"), ("a", "X")]


def test_newest_look_alike_is_moved_to_the_corpus_by_doi():
    m = matches(a=work("W1"), b=work("W2", doi="10.1/b"))
    twin = work("W9", ["W1"], doi="10.1/b")
    assert not select(m, {}, {}, {}, Bounds(min_links=1), newest=pool(twin)).newest
