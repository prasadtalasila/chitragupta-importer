"""OpenAlex work records."""

from network_fixture import work_json

from chitragupta_importer.network.works import SELECT, short_id, work_from_json


def test_work_from_json_reads_every_field():
    work = work_from_json(
        work_json(
            "W1",
            doi="https://doi.org/10.1/ABC",
            referenced_works=["https://openalex.org/W2"],
        )
    )
    assert work.id == "W1" and work.doi == "10.1/abc"
    assert work.referenced_works == ("W2",)
    assert work.title == "A title" and work.year == 2020
    assert work.venue == "A Journal" and work.authors == ("Ada", "Bob")
    assert (work.cited_by_count, work.fwci) == (7, 1.5)
    assert work.counts_by_year == ((2021, 3), (2020, 4))
    assert work.retracted is False and work.work_type == "article"
    assert work.subfield == "A Subfield"
    assert work.oa_url == "https://example.org/a.pdf"


def test_work_from_json_tolerates_nulls():
    work = work_from_json(
        work_json(
            "W1",
            title=None,
            primary_location=None,
            primary_topic=None,
            fwci=None,
            open_access={"oa_url": None},
            authorships=[],
        )
    )
    assert (work.title, work.venue, work.subfield, work.oa_url) == ("", "", "", "")
    assert work.fwci is None and not work.authors


def test_work_from_json_tolerates_missing_fields():
    work = work_from_json({"id": "https://openalex.org/W9"})
    assert work.id == "W9" and work.doi == "" and work.year is None
    assert not work.counts_by_year and not work.referenced_works
    assert work.retracted is None and work.work_type == ""


def test_work_from_json_tolerates_null_nested_parents():
    work = work_from_json(
        work_json(
            "W1",
            primary_location={"source": None},
            primary_topic={"subfield": None},
            open_access=None,
            doi=None,
        )
    )
    assert (work.venue, work.subfield, work.oa_url, work.doi) == ("", "", "", "")


def test_short_id():
    assert short_id("https://openalex.org/W12") == "W12" and short_id("W12") == "W12"


def test_select_lists_the_requested_fields():
    assert SELECT.split(",", maxsplit=1)[0] == "id" and "referenced_works" in SELECT
