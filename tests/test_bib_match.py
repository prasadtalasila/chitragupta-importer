"""Reading the user's entries and finding their OpenAlex works."""

import pytest
from bib_run_fixture import NOT_FOUND, World, entry, openalex_work, results
from network_fixture import json_response

from chitragupta_importer.network.works import BIB_SELECT
from chitragupta_importer.byline import author_names, surname
from chitragupta_importer.sources.bib.match import match_entry


def find(tmp_path, bib_entry, **api):
    """match_entry over scripted replies; `doi`, `arxiv` and `search` name the requests."""
    urls = {"doi": "/works/doi:", "arxiv": "/works/arxiv:", "search": "title.search"}
    world = World(tmp_path, {urls[name]: response for name, response in api.items()})
    return match_entry(bib_entry, world.tools().client), world.client.transport.calls


def test_author_names_read_both_orders_and_latex():
    text = r"L{\"u}decke, Anna and Jean de la Fontaine AND {\O}stergaard, Bo and others"
    assert author_names(text) == ("Anna Lüdecke", "Jean de la Fontaine", "Bo Østergaard")
    assert not author_names("")


def test_author_names_split_ties_and_joined_initials():
    text = r"Bernhard K.~Aichernig and B.Aichernig and Abrial, J.-R. and Pe\~{n}a, A."
    assert author_names(text) == (
        "Bernhard K. Aichernig",
        "B. Aichernig",
        "J.-R. Abrial",
        "A. Peña",
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Anna Lüdecke", "ludecke"),
        ("Østergaard, Bo", "ostergaard"),
        ("", ""),
        ("van Beek", "beek"),
        ("B.Aichernig", "aichernig"),
    ],
)
def test_surname_ignores_case_and_accents(name, expected):
    assert surname(name) == expected


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({"doi": r"10.1007/978-3_1"}, "10.1007/978-3_1"),
        ({"doi": r"10.1007/978-3\_1"}, "10.1007/978-3_1"),
        ({"doi": "https://doi.org/10.1145/ABC"}, "10.1145/abc"),
        ({"url": "https://doi.org/10.1145/9"}, "10.1145/9"),
        ({"url": "https://example.org/10.1145/9"}, ""),
        ({"doi": r"10.1145/\input{/etc/passwd}"}, ""),
        ({"doi": "10.1145/^^5cinput"}, ""),
        ({"doi": "none"}, ""),
        ({}, ""),
    ],
)
def test_doi_of_an_entry(values, expected):
    assert entry(**values).doi == expected


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({"eprint": "2305.07244v2"}, "2305.07244"),
        ({"journal": "arXiv preprint arXiv:2305.07244"}, "2305.07244"),
        ({"url": "https://arxiv.org/abs/2305.07244"}, "2305.07244"),
        ({"eprint": "hal-01"}, ""),
    ],
)
def test_arxiv_id_of_an_entry(values, expected):
    assert entry(**values).arxiv == expected


def test_year_comes_from_the_date_when_there_is_no_year():
    assert entry(year=None, date="2021-05-03").year == 2021
    assert entry(year="in press").year is None


def test_match_by_doi_needs_the_same_title(tmp_path):
    same, calls = find(tmp_path, entry(doi="10.1000/w1"), doi=json_response(openalex_work()))
    assert same.work.id == "W1"
    assert len(calls) == 1
    assert BIB_SELECT in calls[0]


def test_wrong_doi_falls_back_to_the_title_and_then_conflicts(tmp_path):
    other = json_response(openalex_work("W9", title="Unrelated"))
    found, _ = find(tmp_path, entry(doi="10.1000/w9"), doi=other, search=results(openalex_work()))
    assert found is None


def test_arxiv_link_to_another_work_is_not_a_match(tmp_path):
    found, _ = find(
        tmp_path,
        entry(eprint="2305.07244"),
        arxiv=json_response(openalex_work("W9", title="Unrelated")),
        search=results(openalex_work()),
    )
    assert found.work.id == "W1"
    assert found.arxiv == "2305.07244"
    assert found.arxiv_from_bib


def test_series_as_venue_does_not_matter(tmp_path):
    work = openalex_work(primary_location={"source": {"display_name": "Lecture Notes"}})
    conference = entry(entry_type="inproceedings", booktitle="A Conference")
    assert find(tmp_path, conference, search=results(work))[0].work.venue == "Lecture Notes"


@pytest.mark.parametrize(
    ("values", "work", "matched"),
    [
        ({"title": r"Twin \& Ships"}, {"title": "Twin and ships"}, True),
        ({"title": r"Twin \& Ships"}, {"title": "Twin &amp; ships"}, True),
        ({"year": "2022"}, {}, True),
        ({"year": "2023"}, {}, False),
        ({"year": None}, {}, False),
        ({}, {"publication_year": None}, False),
        ({"author": "Lovelace, Ada and others"}, {}, True),
        ({"author": "Turing, Alan and others"}, {}, False),
        ({"author": "Lovelace, Ada"}, {}, False),
        ({"author": None}, {}, False),
        ({"author": "others"}, {}, False),
    ],
)
def test_agreement_after_a_title_search(tmp_path, values, work, matched):
    found, _ = find(tmp_path, entry(**values), search=results(openalex_work(**work)))
    assert (found is not None) is matched


def test_published_work_wins_and_gets_its_preprints_arxiv_id(tmp_path):
    works = (openalex_work("W1"), openalex_work("W2", type="preprint", arxiv="2305.07244"))
    found, _ = find(tmp_path, entry(), search=results(*works))
    assert (found.work.id, found.arxiv, found.arxiv_from_bib) == ("W1", "2305.07244", False)


def test_preprints_that_disagree_give_no_arxiv_id(tmp_path):
    twins = [openalex_work(f"W{n}", type="preprint", arxiv=f"2305.0000{n}") for n in (2, 3)]
    assert find(tmp_path, entry(), search=results(openalex_work(), *twins))[0].arxiv == ""


@pytest.mark.parametrize(
    ("works", "chosen"),
    [
        ([{"pdf": False, "publication_year": 2021}, {}], "W2"),
        ([{"publication_year": 2020}, {"publication_year": 2021}], "W2"),
        ([{"publication_year": 2021}, {"publication_year": 2020}], "W1"),
        ([{}, {}], "W1"),
        ([{"pdf": False}, {"pdf": False, "publication_year": 2021}], "W2"),
        ([{"pdf": False}, {"type": "preprint"}], "W2"),
        ([{"pdf": False}, {"type": "preprint", "arxiv": "2305.07244"}], "W1"),
        (
            [
                {"pdf": False, "publication_year": 2021},
                {},
                {"type": "preprint", "arxiv": "2305.07244"},
            ],
            "W2",
        ),
    ],
)
def test_of_several_versions_one_with_a_pdf_then_the_latest_is_taken(tmp_path, works, chosen):
    listed = [openalex_work(f"W{n}", **work) for n, work in enumerate(works, start=1)]
    for order in (listed, listed[::-1]):
        assert find(tmp_path, entry(), search=results(*order))[0].work.id == chosen


def test_match_says_whether_openalex_lists_another_published_version(tmp_path):
    preprint = openalex_work("W2", type="preprint", arxiv="2305.07244")
    alone, _ = find(tmp_path / "a", entry(), search=results(openalex_work("W1"), preprint))
    several, _ = find(
        tmp_path / "b", entry(), search=results(openalex_work("W1"), openalex_work("W3"))
    )
    assert (alone.other_versions, several.other_versions) == (False, True)


def test_lone_preprint_is_taken(tmp_path):
    found, _ = find(
        tmp_path,
        entry(doi="10.1000/none"),
        doi=NOT_FOUND,
        search=results(openalex_work(type="preprint", doi=None)),
    )
    assert found.work.id == "W1"


def test_entry_without_a_title_is_not_looked_up(tmp_path):
    assert find(tmp_path, entry(title=None)) == (None, [])
