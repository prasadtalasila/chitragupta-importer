"""The network run: plan from the bibliography, write the GEXF and the lock."""

from datetime import date

import pytest
from network_fixture import json_response, make_client, work_json

from chitragupta_importer.network.client import Counts
from chitragupta_importer.network.run import (
    CACHE,
    NETWORK,
    OPENALEX_LOCK,
    NetworkRefused,
    plan_network,
    write_network,
)
from chitragupta_importer.network.select import Bounds
from chitragupta_importer.network.transport import Response
from chitragupta_importer.run import BIBLIOGRAPHY, WriteFailed

TODAY = date(2026, 12, 21)


def entry(citekey: str, doi: str = "") -> str:
    doi_line = f"  doi = {{{doi}}},\n" if doi else ""
    return (
        f"@article{{{citekey},\n  title = {{A title}},\n  author = {{Ada, Lovelace}},\n"
        f"  year = {{2020}},\n  journal = {{J}},\n{doi_line}}}\n"
    )


A, B, C = entry("a", "10.1/w1"), entry("b", "10.1/w2"), entry("c")


def ids(*works: str) -> Response:
    return json_response({"results": [{"id": f"https://openalex.org/{w}"} for w in works]})


def refs(*works: str) -> list[str]:
    return [f"https://openalex.org/{w}" for w in works]


RESPONSES = {
    "doi:10.1/w1": json_response(work_json("W1", referenced_works=refs("W10", "W11", "W12", "W2"))),
    "doi:10.1/w2": json_response(work_json("W2", referenced_works=refs("W10", "W11"))),
    "title.search:": json_response({"results": []}),
    "cites:W1": ids("W20"),
    "cites:W2": ids("W20", "W21"),
    "ids.openalex:W10": json_response(
        {"results": [work_json(w, referenced_works=[]) for w in ("W10", "W11", "W12")]}
    ),
    "ids.openalex:W20": json_response(
        {
            "results": [
                work_json("W20", referenced_works=refs("W1", "W2")),
                work_json("W21", referenced_works=refs("W2")),
            ]
        }
    ),
}


def papers_dir(root, entries):
    papers = root / "papers"
    papers.mkdir()
    (papers / BIBLIOGRAPHY).write_text("\n".join(entries), encoding="utf-8")
    return papers


def test_missing_bibliography_refused(tmp_path):
    client = make_client(tmp_path / CACHE)
    with pytest.raises(NetworkRefused, match=r"no bibliography\.bib in .*; run an import first"):
        write_network(tmp_path, client, Bounds(), TODAY)


def test_unreadable_bibliography_refused(tmp_path):
    (tmp_path / BIBLIOGRAPHY).mkdir()
    with pytest.raises(NetworkRefused, match=r"bibliography\.bib"):
        write_network(tmp_path, make_client(tmp_path / CACHE), Bounds(), TODAY)


def test_unreadable_lock_refused(tmp_path):
    papers = papers_dir(tmp_path, [A])
    (papers / OPENALEX_LOCK).mkdir()
    with pytest.raises(NetworkRefused, match=r"openalex\.lock"):
        write_network(papers, make_client(papers / CACHE), Bounds(), TODAY)


def test_malformed_lock_refused_names_line(tmp_path):
    papers = papers_dir(tmp_path, [A])
    (papers / OPENALEX_LOCK).write_text("a\tW1\nbroken\n", encoding="utf-8")
    with pytest.raises(NetworkRefused, match=r"openalex\.lock.*line 2"):
        write_network(papers, make_client(papers / CACHE), Bounds(), TODAY)
    assert not (papers / NETWORK).exists()


def test_writes_gexf_and_lock(tmp_path):
    papers = papers_dir(tmp_path, [A, B])
    client = make_client(papers / CACHE, responses=RESPONSES)
    write_network(papers, client, Bounds(min_links=1), TODAY)
    assert "<gexf" in (papers / NETWORK).read_text(encoding="utf-8")
    assert (papers / OPENALEX_LOCK).read_text(encoding="utf-8") == "a\tW1\nb\tW2\n"


def test_summary_counts(tmp_path):
    client = make_client(tmp_path, responses=RESPONSES)
    bounds = Bounds(max_cited=2, min_links=1)
    plan, summary = plan_network("\n".join([A, B, C]), "", client, bounds, TODAY)
    assert summary.matched == {"doi": 2}
    assert summary.unmatched == {"no-match": ["c"]}
    assert summary.rewrites == 0
    assert summary.seen == (3, 2)
    assert summary.kept == (2, 2)
    assert (summary.nodes, summary.edges) == (7, 8)
    assert isinstance(summary.counts, Counts)
    assert plan.lock == "a\tW1\nb\tW2\n"


def test_newest_counted_apart_from_citing(tmp_path):
    client = make_client(tmp_path, responses=RESPONSES)
    bounds = Bounds(max_citing=1, max_citing_per_paper=2, min_links=1)
    _, summary = plan_network("\n".join([A, B]), "", client, bounds, TODAY)
    assert summary.kept[1] == 1
    assert summary.newest == 1


def test_renamed_paper_stays_pinned_on_the_next_run(tmp_path):
    bibliography = entry("aaa") + "\n@comment{cg-renames v1\nzzz\taaa\n}\n"
    responses = {"works/W1?": json_response(work_json("W1")), "cites:W1": ids()}
    lock = "zzz\tW1\n"
    for _ in range(2):
        client = make_client(tmp_path, responses=responses)
        plan, summary = plan_network(bibliography, lock, client, Bounds(), TODAY)
        assert summary.matched == {"pinned": 1}
        assert not summary.unmatched
        lock = plan.lock
    assert lock == "aaa\tW1\nzzz\tW1\n"


def test_summary_names_the_same_work_holder(tmp_path):
    client = make_client(tmp_path, responses=RESPONSES)
    _, summary = plan_network(A, "z\tW1\n", client, Bounds(), TODAY)
    assert summary.unmatched == {"same-work": ["a"]}
    assert summary.same_work == {"a": "z"}


def test_write_failure_raises_write_failed(tmp_path):
    papers = papers_dir(tmp_path, [A, B])
    (papers / NETWORK).mkdir()
    client = make_client(papers / CACHE, responses=RESPONSES)
    with pytest.raises(WriteFailed, match=r"citation-network\.gexf"):
        write_network(papers, client, Bounds(min_links=1), TODAY)


def test_failure_keeps_old_files_and_cache_then_resumes(tmp_path):
    papers = papers_dir(tmp_path, [A, B])
    (papers / NETWORK).write_text("old")
    (papers / OPENALEX_LOCK).write_text("")
    failing = make_client(
        papers / CACHE, responses=RESPONSES | {"cites:W2": Response(429, {}, b"")}
    )
    with pytest.raises(NetworkRefused, match="rerun to resume"):
        write_network(papers, failing, Bounds(), TODAY)
    assert (papers / NETWORK).read_text() == "old"
    assert (papers / OPENALEX_LOCK).read_text() == ""
    assert any((papers / CACHE).iterdir())
    resumed = make_client(papers / CACHE, responses=RESPONSES)
    write_network(papers, resumed, Bounds(), TODAY)
    assert resumed.counts.cache_hits > 0
