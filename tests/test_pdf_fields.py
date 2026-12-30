"""The fields read from one PDF."""

import pytest
from pdf_fixture import XMP, write_pdf

from chitragupta_importer.sources.pdf.fields import authors, describe
from chitragupta_importer.sources.pdf.xmp import xmp_fields


def test_xmp_comes_before_the_basic_metadata(tmp_path):
    path = write_pdf(
        tmp_path / "x.pdf", small="doi:10.1000/cited", xmp=XMP,
        title="Other", author="Ada", creationDate="D:20200101",
    )  # fmt: skip

    found = describe(path)

    assert found.title_source == "metadata"
    assert found.fields == {
        "title": "Real Title", "author": "Ada Lovelace and Bob Byron", "year": "2011",
        "journal": "Ships", "number": "2", "volume": "7", "pages": "3--9",
        "publisher": "Ship Press", "doi": "10.1000/real",
    }  # fmt: skip


def test_without_xmp_the_basic_metadata_and_page_one_are_used(tmp_path):
    path = write_pdf(
        tmp_path / "x.pdf", "Ignored", "See doi:10.1000/xyz.",
        title="Fire {Safety}", author="Ada Lovelace; Bob Byron", creationDate="D:20190102",
    )  # fmt: skip

    assert describe(path).fields == {
        "title": "Fire Safety", "author": "Ada Lovelace and Bob Byron",
        "year": "2019", "doi": "10.1000/xyz",
    }  # fmt: skip


def test_a_junk_title_gives_the_largest_text_of_page_one(tmp_path):
    path = write_pdf(tmp_path / "x.pdf", "Boiler Manual", "small print",
                     title="Microsoft Word - a.doc", author="admin")  # fmt: skip

    found = describe(path)

    assert (found.fields, found.title_source) == ({"title": "Boiler Manual"}, "page")


@pytest.mark.parametrize("password", ["", "secret"])
def test_a_pdf_with_no_text_is_named_after_its_file(tmp_path, password):
    path = write_pdf(tmp_path / "scan_of_lease.pdf", password=password)

    found = describe(path)

    assert (found.fields["title"], found.title_source) == ("scan of lease", "file name")


def test_a_file_name_without_a_word_gives_untitled(tmp_path):
    assert describe(write_pdf(tmp_path / "_.pdf")).fields["title"] == "Untitled"


@pytest.mark.parametrize(
    "written, expected",
    [
        ("Ada Lovelace, Bob Byron", "Ada Lovelace and Bob Byron"),
        ("Ada Lovelace, Bob Byron and Cy Twombly", "Ada Lovelace and Bob Byron and Cy Twombly"),
        ("Ada Lovelace & Bob Byron", "Ada Lovelace and Bob Byron"),
        ("Lovelace, Ada", "Lovelace, Ada"),
        ("Lovelace, Ada; Byron, Bob", "Lovelace, Ada and Byron, Bob"),
    ],
)
def test_splits_a_list_of_authors_but_not_one_name(written, expected):
    assert authors(written) == expected


@pytest.mark.parametrize(
    "xml",
    ["", "<x:xmpmeta", '<!DOCTYPE a [<!ENTITY b "c">]><a/>', "<a>" + "x" * 1_000_001 + "</a>"],
)
def test_unreadable_or_unsafe_xmp_gives_nothing(xml):
    assert not xmp_fields(xml)


def test_xmp_leaves_out_empty_and_foreign_properties():
    xml = """<a xmlns:o="http://example.com/" xmlns:p="http://prismstandard.org/n/">
    <o:title>no</o:title><r p:number="{}"/><p:volume> </p:volume><p:other>no</p:other></a>"""
    assert not xmp_fields(xml)
