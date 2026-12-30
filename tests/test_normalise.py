"""Tests for the normalised match keys."""

import pytest

from chitragupta_importer.normalise import normal_doi


@pytest.mark.parametrize(
    "prefix",
    [
        "",
        "doi:",
        "DOI: ",
        "http://doi.org/",
        "https://doi.org/",
        "http://dx.doi.org/",
        "https://dx.doi.org/",
        "https://www.doi.org/",
    ],
)
def test_normal_doi_strips_every_resolver_prefix(prefix):
    """Every spelling of a DOI gives the same key."""
    assert normal_doi(f" {prefix}10.1000/ABC ") == "10.1000/abc"


def test_normal_doi_keeps_a_prefix_inside_the_doi():
    """Only a leading prefix is dropped."""
    assert normal_doi("10.1000/doi:1") == "10.1000/doi:1"
