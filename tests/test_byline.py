"""When two records have the same title, authors and year."""

import pytest

from chitragupta_importer.byline import fields_byline

FULL = {"title": "Twin Ships", "author": "Lovelace, Ada and Byron, Bob", "year": "2020"}


@pytest.mark.parametrize(
    ("change", "same"),
    [
        ({}, True),
        ({"title": r"{T}win \emph{ships}", "author": "B. Byron and A. Lovelace"}, True),
        ({"author": "Lovelace, Ada and others"}, True),
        ({"author": "Turing, Alan and others"}, False),
        ({"author": "others"}, False),
        ({"author": "Lovelace, Ada"}, False),
        ({"author": ""}, False),
        ({"year": ""}, False),
        ({"year": "2021"}, False),
        ({"title": ""}, False),
    ],
)
def test_agreement_is_the_same_both_ways(change, same):
    ours, theirs = fields_byline(FULL), fields_byline({**FULL, **change})
    assert ours.agrees(theirs) is same
    assert theirs.agrees(ours) is same


def test_two_records_without_a_title_or_year_do_not_agree():
    for name in ("title", "year", "author"):
        empty = fields_byline({**FULL, name: ""})
        assert not empty.agrees(empty)
