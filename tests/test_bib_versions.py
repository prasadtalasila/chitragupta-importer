"""Which publication details OpenAlex's version of a paper may add to the entry cited."""

from dataclasses import replace

import pytest
from bib_run_fixture import match

from chitragupta_importer.sources.bib.metadata import merged_fields

DETAILS = {
    "volume": "9",
    "number": "2",
    "pages": "1--8",
    "publisher": "A Press",
    "journal": "A Venue",
}
WORK = {
    "biblio": {"volume": "9", "issue": "2", "first_page": "1", "last_page": "8"},
    "primary_location": {
        "source": {"display_name": "A Venue", "host_organization_name": "A Press"}
    },
    "best_oa_location": {"pdf_url": "https://e.org/x.pdf"},
}


def merged(entry_fields, **overrides):
    """The publication details written, all fields and the notes; the work is of 2020."""
    found, notes = merged_fields(match(entry_fields, **(WORK | overrides)))
    return {name: found[name] for name in DETAILS if name in found}, found, notes


@pytest.mark.parametrize(
    ("entry_fields", "work_type"),
    [
        ({}, "article"),
        ({"year": None}, "article"),
        ({"year": "2019", "doi": "10.1000/W1"}, "article"),
        ({"doi": "10.1000/w1"}, "report"),
    ],
)
def test_details_of_the_version_cited_are_filled_in(entry_fields, work_type):
    details, _, notes = merged(entry_fields, type=work_type)
    assert details == DETAILS and not notes


@pytest.mark.parametrize("entry_type", ["techreport", "report"])
def test_details_of_a_report_are_filled_in_for_a_report(entry_type):
    details, _, notes = merged({"entry_type": entry_type}, type="report")
    assert details == {n: v for n, v in DETAILS.items() if n != "journal"} and not notes


@pytest.mark.parametrize(
    ("entry_fields", "work_type"),
    [
        ({"year": "2019"}, "article"),
        ({"year": "2019", "doi": "10.1000/other"}, "article"),
        ({}, "report"),
        ({"year": None}, "report"),
    ],
)
def test_details_of_another_version_are_not_filled_in(entry_fields, work_type):
    details, found, notes = merged(entry_fields, type=work_type)
    assert not details
    assert notes == (
        "used the 2020 version (10.1000/w1); volume, number, pages, publisher, journal not"
        f" filled in, since this {work_type} is not the version cited",
    )
    assert found["year"] == (entry_fields.get("year", "2020") or "2020")
    assert (found["doi"], found["pdf_url"]) == ("10.1000/w1", "https://e.org/x.pdf")
    assert found["oa_url"] == "https://example.org/a.pdf"


@pytest.mark.parametrize("entry_type", ["techreport", "report"])
def test_a_report_gets_no_details_of_an_article(entry_type):
    details, _, notes = merged({"entry_type": entry_type}, type="article")
    assert not details and len(notes) == 1


def test_other_gaps_are_filled_from_another_version():
    _, found, _ = merged({"author": None, "year": "2019"})
    assert found["author"] == "Ada Lovelace and Bob Byron"


def test_own_details_are_kept_and_not_noted():
    own = {"volume": "3", "number": "1", "pages": "5", "publisher": "Mine", "journal": "Ours"}
    details, _, notes = merged({"year": "2019", **own})
    assert details == own and not notes


def test_versions_with_the_same_details_are_noted_without_a_field():
    found = replace(match(**WORK), other_versions=True)
    assert merged_fields(found)[1] == (
        "OpenAlex lists it more than once; used the 2020 version (10.1000/w1)",
    )


def test_version_without_a_year_or_doi_is_named():
    _, _, notes = merged({"volume": "3"}, publication_year=None, doi=None)
    assert notes[0].startswith("used the undated version (W1); number, pages,")
