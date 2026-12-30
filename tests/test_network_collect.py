"""Collecting cited and citing candidates from OpenAlex."""

from network_fixture import json_response, make_client, work_json

from chitragupta_importer.network.collect import collect
from chitragupta_importer.network.matching import MatchResult
from chitragupta_importer.network.select import Bounds
from chitragupta_importer.network.works import work_from_json


def corpus(**refs: list[str]) -> MatchResult:
    """Matched corpus works: citekey -> work W<citekey> citing the given IDs."""
    works = {
        key: work_from_json(
            work_json(f"W{key}", referenced_works=[f"https://openalex.org/{r}" for r in cited])
        )
        for key, cited in refs.items()
    }
    return MatchResult(works=works)


def results(*ids: str):
    return json_response({"results": [work_json(i) for i in ids]})


def id_list(*ids: str):
    return json_response({"results": [{"id": f"https://openalex.org/{i}"} for i in ids]})


def test_cited_below_min_links_not_fetched(tmp_path):
    matches = corpus(a=["W10", "W11"], b=["W10", "W11"], c=["W10", "Wa"])
    client = make_client(
        tmp_path, responses={"filter=cites:": id_list(), "ids.openalex:": results("W10")}
    )
    cited, citing, _ = collect(matches, client, Bounds(min_links=3))
    assert list(cited) == ["W10"]
    assert not citing
    fetched = [c for c in client.transport.calls if "ids.openalex:" in c]
    assert len(fetched) == 1
    assert "W11" not in fetched[0]
    assert "Wa" not in fetched[0]


def test_citing_union_excludes_corpus(tmp_path):
    matches = corpus(a=[], b=[])
    client = make_client(
        tmp_path,
        responses={
            "cites:Wa": id_list("W5", "Wb"),
            "cites:Wb": id_list("W5", "W6"),
            "ids.openalex:": results("W5", "W6"),
        },
    )
    cited, citing, _ = collect(matches, client, Bounds())
    assert not cited
    assert list(citing) == ["W5", "W6"]


def test_merged_work_is_keyed_by_returned_id(tmp_path):
    matches = corpus(a=["W10"])
    client = make_client(tmp_path, responses={"cites:": id_list(), "ids.openalex:": results("W99")})
    cited, _, _ = collect(matches, client, Bounds(min_links=1))
    assert list(cited) == ["W99"]


def test_requests_in_sorted_order(tmp_path):
    matches = corpus(b=["W30", "W20"], a=["W20", "W30"])
    client = make_client(
        tmp_path,
        responses={
            "cites:Wa": id_list("W9", "W7"),
            "cites:Wb": id_list("W8"),
            "ids.openalex:W20": results("W20", "W30"),
            "ids.openalex:W7": results("W7", "W8", "W9"),
        },
    )
    collect(matches, client, Bounds(min_links=2))
    calls = client.transport.calls
    assert len(calls) == 4
    assert "ids.openalex:W20|W30" in calls[0]
    assert "cites:Wa" in calls[1]
    assert "cites:Wb" in calls[2]
    assert "ids.openalex:W7|W8|W9" in calls[3]


FULL_LISTS = {
    "cites:Wa&sort=cited_by_count": id_list("W5", "W6"),
    "cites:Wa&sort=publication_date": id_list("W6", "W7", "Wa"),
    "ids.openalex:W5|W6&": results("W5", "W6"),
    "ids.openalex:W7&": results("W7"),
}


def test_newest_kept_apart_from_most_cited(tmp_path):
    client = make_client(tmp_path, responses=FULL_LISTS)
    _, citing, newest = collect(corpus(a=[]), client, Bounds(max_citing_per_paper=2))
    assert list(citing) == ["W5", "W6"]
    assert sorted(newest) == ["W6", "W7"]


def test_newest_not_asked_for_when_most_cited_list_is_short(tmp_path):
    client = make_client(
        tmp_path, responses={"cites:Wa": id_list("W5"), "ids.openalex:": results("W5")}
    )
    _, _, newest = collect(corpus(a=[]), client, Bounds(max_citing_per_paper=2))
    assert not newest
    assert not [c for c in client.transport.calls if "publication_date" in c]


def test_newest_not_asked_for_when_turned_off(tmp_path):
    client = make_client(tmp_path, responses=FULL_LISTS)
    bounds = Bounds(max_citing_per_paper=2, max_newest_citing=0)
    assert not collect(corpus(a=[]), client, bounds)[2]
    assert not [c for c in client.transport.calls if "publication_date" in c]
