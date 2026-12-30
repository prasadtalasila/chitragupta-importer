"""Tests for writing the citation network as GEXF."""

import re
import xml.etree.ElementTree as ET
from datetime import date

import networkx as nx

from chitragupta_importer.network.corpus import Corpus, CorpusPaper
from chitragupta_importer.network.gexf import build_graph, description_for, gexf_text
from chitragupta_importer.network.matching import MatchResult, Unmatched
from chitragupta_importer.network.select import Bounds, Selection
from chitragupta_importer.network.works import Work

TODAY = date(2026, 12, 21)
NS = "{http://www.gexf.net/1.2draft}"


def work(wid, **kw):
    fields = {
        "doi": "", "title": "", "year": None, "venue": "", "authors": (),
        "cited_by_count": None, "fwci": None, "counts_by_year": (),
        "retracted": None, "work_type": "", "subfield": "", "oa_url": "",
        "referenced_works": (),
    }  # fmt: skip
    return Work(wid, **{**fields, **kw})


def paper(citekey, year=2020, missing=()):
    return CorpusPaper(citekey, "", "", "T", "S", year, "", missing)


def corpus(*papers):
    return Corpus(papers, {}, "abc123")


def sample():
    cor = corpus(paper("a"), paper("b", year=None, missing=("doi", "year")), paper("c"))
    matched = work(
        "W1", cited_by_count=7, fwci=1, retracted=False, work_type="article", subfield="AI",
        counts_by_year=((2026, 2), (2025, 3), (2024, 1), (2023, 9)),
    )  # fmt: skip
    ext = work(
        "W9", title="Out", year=2019, venue="Venue", doi="10.1/x", oa_url="http://oa",
        authors=("Ann Lee", "Bo Chen", "Cy Dunn", "Di Eve"), cited_by_count=3, fwci=0.5,
        retracted=True, work_type="review", subfield="ML", counts_by_year=((2026, 1),),
    )  # fmt: skip
    matches = MatchResult(
        works={"a": matched},
        unmatched={"b": Unmatched("not found", ("doi", "year"), ("W3", "W4"))},
    )
    sel = Selection({"W9": ext}, [("W9", "a"), ("a", "c")], {"W9": "b"}, (1, 1))
    return cor, matches, sel


def test_round_trip_with_networkx(tmp_path):
    graph = build_graph(*sample(), TODAY)
    path = tmp_path / "n.gexf"
    path.write_text(gexf_text(graph, {"k": "v"}), encoding="utf-8")
    back = nx.read_gexf(path)
    assert sorted(back.nodes) == ["W9", "a", "b", "c"]
    assert list(back.edges) == list(graph.edges)
    for node in graph.nodes:
        assert back.nodes[node] == {**graph.nodes[node]} | {"label": back.nodes[node]["label"]}
    assert back.nodes["a"]["citations_recent"] == 6
    assert back.nodes["a"]["fwci"] == 1.0


def test_node_ids_sorted_and_edges_in_order():
    graph = build_graph(*sample(), TODAY)
    assert list(graph.nodes) == ["W9", "a", "b", "c"]
    assert list(graph.edges) == [("W9", "a"), ("a", "c")]


def test_matched_and_external_attributes():
    graph = build_graph(*sample(), TODAY)
    assert graph.nodes["a"] == {
        "kind": "corpus", "year": 2020, "matched": True, "openalex": "W1",
        "cited_by_count": 7, "fwci": 1.0, "citations_recent": 6, "retracted": False,
        "work_type": "article", "subfield": "AI",
    }  # fmt: skip
    assert graph.nodes["W9"] == {
        "kind": "external", "label": "Lee 2019", "year": 2019, "cited_by_count": 3,
        "fwci": 0.5, "citations_recent": 1, "retracted": True, "work_type": "review",
        "subfield": "ML", "title": "Out", "authors": "Ann Lee; Bo Chen; Cy Dunn",
        "venue": "Venue", "doi": "10.1/x", "oa_url": "http://oa", "maybe_corpus": "b",
    }  # fmt: skip


def test_label_falls_back_to_id():
    cor, matches, sel = sample()
    sel.external["W9"] = work("W9", year=2019)
    assert build_graph(cor, matches, sel, TODAY).nodes["W9"]["label"] == "W9"
    sel.external["W9"] = work("W9", authors=("Ann Lee",))
    assert build_graph(cor, matches, sel, TODAY).nodes["W9"]["label"] == "W9"


def test_unmatched_corpus_node_attributes():
    graph = build_graph(*sample(), TODAY)
    assert graph.nodes["b"] == {
        "kind": "corpus", "matched": False, "unmatched_reason": "not found",
        "missing_fields": "doi; year", "candidates": "W3; W4",
    }  # fmt: skip
    assert graph.nodes["c"] == {"kind": "corpus", "year": 2020, "matched": False}


def test_same_work_node_names_the_holder():
    cor, matches, sel = sample()
    matches.unmatched["c"] = Unmatched("same-work", (), holder="a")
    graph = build_graph(cor, matches, sel, TODAY)
    assert graph.nodes["c"]["same_work_as"] == "a"
    assert "same_work_as" not in graph.nodes["b"]


def test_characters_xml_forbids_are_dropped(tmp_path):
    cor, matches, sel = sample()
    sel.external["W9"] = work("W9", title="A\x02B\x0bC\x00D￾￿E\ud800F")
    path = tmp_path / "n.gexf"
    text = gexf_text(build_graph(cor, matches, sel, TODAY), {})
    path.write_text(text, encoding="utf-8", errors="surrogatepass")
    assert nx.read_gexf(path).nodes["W9"]["title"] == "ABCDEF"


def test_null_attributes_left_off():
    cor, matches, sel = sample()
    sel.external["W9"] = work("W9", title="Out", fwci=None, venue="")
    node = build_graph(cor, matches, sel, TODAY).nodes["W9"]
    assert "fwci" not in node
    assert "venue" not in node
    assert node["title"] == "Out"


def test_citations_recent_uses_three_years():
    cor, matches, sel = sample()
    assert build_graph(cor, matches, sel, TODAY).nodes["a"]["citations_recent"] == 6
    quiet = work("W1", counts_by_year=((2020, 5),))
    matches.works["a"] = quiet
    assert build_graph(cor, matches, sel, TODAY).nodes["a"]["citations_recent"] == 0
    matches.works["a"] = work("W1")
    assert "citations_recent" not in build_graph(cor, matches, sel, TODAY).nodes["a"]


def test_description_for_lines():
    bounds = Bounds(1, 2, 3, 4, 5)
    assert description_for(corpus(), bounds) == {
        "format": "cg-citation-network", "version": "1", "bibliography_sha256": "abc123",
        "max_cited": "1", "max_citing": "2", "max_citing_per_paper": "3", "min_links": "4",
        "max_newest_citing": "5",
    }  # fmt: skip


def test_meta_description_lines():
    graph = build_graph(*sample(), TODAY)
    desc = description_for(corpus(), Bounds())
    root = ET.fromstring(gexf_text(graph, desc))
    meta = root.find(f"{NS}meta")
    text = meta.find(f"{NS}description").text
    assert text.splitlines() == [f"{k}={v}" for k, v in desc.items()]
    assert meta.get("lastmodifieddate")


def without_date(text):
    return re.sub(r' lastmodifieddate="[^"]*"', "", text)


def test_same_input_same_bytes_except_date():
    desc = description_for(corpus(), Bounds())
    first = gexf_text(build_graph(*sample(), TODAY), desc)
    second = gexf_text(build_graph(*sample(), TODAY), desc)
    assert without_date(first) == without_date(second)
    assert isinstance(first, str)
