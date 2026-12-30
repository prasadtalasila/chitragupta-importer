"""Write the citation network as GEXF, with the build record in `<meta>`."""

import re
from collections.abc import Mapping
from datetime import date
from io import BytesIO
from typing import Any
from xml.etree.ElementTree import SubElement

import networkx as nx
from networkx.readwrite.gexf import GEXFWriter

from chitragupta_importer.network.corpus import Corpus, CorpusPaper
from chitragupta_importer.network.matching import MatchResult, Unmatched
from chitragupta_importer.network.select import Bounds, Selection
from chitragupta_importer.network.works import Work

_RECENT_YEARS = 3
_NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def _xml_safe(value: Any) -> Any:
    """A string without the characters XML 1.0 forbids; other values unchanged."""
    return _NOT_XML.sub("", value) if isinstance(value, str) else value


def _present(attrs: Mapping[str, Any]) -> dict[str, Any]:
    """The known attributes, XML-safe: neither None nor empty."""
    safe = {key: _xml_safe(value) for key, value in attrs.items()}
    return {key: value for key, value in safe.items() if value is not None and value != ""}


def _recent(work: Work, today: date) -> int | None:
    """Citations in the last three years, or None when OpenAlex gave no counts."""
    if not work.counts_by_year:
        return None
    years = range(today.year - _RECENT_YEARS + 1, today.year + 1)
    return sum(count for year, count in work.counts_by_year if year in years)


def _openalex(work: Work, today: date) -> dict[str, Any]:
    fwci = None if work.fwci is None else float(work.fwci)
    return {
        "cited_by_count": work.cited_by_count,
        "fwci": fwci,
        "citations_recent": _recent(work, today),
        "retracted": work.retracted,
        "work_type": work.work_type,
        "subfield": work.subfield,
    }


def _corpus_attrs(
    paper: CorpusPaper, work: Work | None, unmatched: Unmatched | None, today: date
) -> dict[str, Any]:
    attrs: dict[str, Any] = {"kind": "corpus", "year": paper.year, "matched": work is not None}
    if work is not None:
        attrs |= {"openalex": work.id} | _openalex(work, today)
    elif unmatched is not None:
        attrs |= {
            "unmatched_reason": unmatched.reason,
            "missing_fields": "; ".join(unmatched.missing),
            "candidates": "; ".join(unmatched.candidates),
            "same_work_as": unmatched.holder,
        }
    return _present(attrs)


def _label(work: Work) -> str:
    """The first author's last name and the year, or the ID when either is unknown."""
    if not work.authors or work.year is None or not work.authors[0].split():
        return work.id
    return f"{work.authors[0].split()[-1]} {work.year}"


def _external_attrs(work: Work, maybe_corpus: str | None, today: date) -> dict[str, Any]:
    return _present(
        {"kind": "external", "label": _label(work), "year": work.year}
        | _openalex(work, today)
        | {
            "title": work.title,
            "authors": "; ".join(work.authors[:3]),
            "venue": work.venue,
            "doi": work.doi,
            "oa_url": work.oa_url,
            "maybe_corpus": maybe_corpus,
        }
    )


def build_graph(
    corpus: Corpus, matches: MatchResult, selection: Selection, today: date
) -> nx.DiGraph:
    """The directed network: nodes in sorted ID order, edges in selection order."""
    nodes = {
        paper.citekey: _corpus_attrs(
            paper,
            matches.works.get(paper.citekey),
            matches.unmatched.get(paper.citekey),
            today,
        )
        for paper in corpus.papers
    }
    for wid, work in selection.external.items():
        nodes[wid] = _external_attrs(work, selection.maybe_corpus.get(wid), today)
    graph = nx.DiGraph()
    for node in sorted(nodes):
        graph.add_node(node, **nodes[node])
    graph.add_edges_from(selection.edges)
    return graph


def description_for(corpus: Corpus, bounds: Bounds) -> dict[str, str]:
    """The build record that goes in `<meta><description>`."""
    return {
        "format": "cg-citation-network",
        "version": "1",
        "bibliography_sha256": corpus.sha256,
        "max_cited": str(bounds.max_cited),
        "max_citing": str(bounds.max_citing),
        "max_citing_per_paper": str(bounds.max_citing_per_paper),
        "min_links": str(bounds.min_links),
        "max_newest_citing": str(bounds.max_newest_citing),
    }


def gexf_text(graph: nx.DiGraph, description: Mapping[str, str]) -> str:
    """The GEXF document, with the description lines added to `<meta>`."""
    writer = GEXFWriter(encoding="utf-8", prettyprint=True, version="1.2draft")
    writer.add_graph(graph)
    meta = writer.xml.find("meta")
    SubElement(meta, "description").text = "\n".join(
        f"{key}={value}" for key, value in description.items()
    )
    out = BytesIO()
    writer.write(out)
    return out.getvalue().decode("utf-8")
