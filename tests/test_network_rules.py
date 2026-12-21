"""Tests for the OpenAlex matching rules."""

import unicodedata
from dataclasses import replace

from chitragupta_importer.network.corpus import CorpusPaper
from chitragupta_importer.network.rules import (
    candidate_agrees,
    same_title,
    surname,
    venue_agrees,
)
from chitragupta_importer.network.works import Work

PAPER = CorpusPaper(
    citekey="k",
    doi="",
    arxiv="",
    title="A Title",
    first_surname="berg",
    year=2020,
    venue="Robotics and Automation",
    missing=(),
)
WORK = Work(
    id="W1",
    doi="",
    title="A title",
    year=2020,
    venue="Robotics and Automation",
    authors=("Jan van der Berg", "Other"),
    cited_by_count=None,
    fwci=None,
    counts_by_year=(),
    retracted=None,
    work_type="",
    subfield="",
    oa_url="",
    referenced_works=(),
)


def test_same_title_drops_bibtex_escapes():
    assert same_title(r"{GPU}s \& the {CPU}", "GPUs & the CPU")
    assert same_title(r"50\% of \$5 \#a\_b", "50% of $5 #a_b")


def test_same_title_drops_text_commands_entirely():
    assert same_title(r"A {\textbackslash} B {\textbar}\textbraceleft{}", r"A \ B |{")
    assert same_title(r"x{\textless}y{\textasciitilde}", "x<y~")


def test_same_title_ignores_the_unicode_normal_form():
    assert same_title(unicodedata.normalize("NFD", "Café Ångström"), "Café Ångström")
    assert same_title("Café", unicodedata.normalize("NFD", "Café"))


def test_same_title_is_false_for_empty_or_different_titles():
    assert not same_title("{}", "!!")
    assert not same_title("One", "Two")


def test_surname_takes_last_word_without_diacritics():
    assert surname("Jan van der Berg") == surname("Berg") == "berg"
    assert surname("José Müller") == "muller"
    assert surname("") == ""


def test_venue_agrees_ignores_filler_and_digits():
    long_name = "Proceedings of the 2019 IEEE International Conference on Robotics and Automation"
    assert venue_agrees(long_name, "Robotics and Automation")
    assert venue_agrees("Robotics and Automation", long_name)
    assert not venue_agrees("Journal of Hydrology", "Robotics and Automation")


def test_venue_agrees_when_either_is_empty_or_has_no_words():
    assert venue_agrees("", "Anything")
    assert venue_agrees("Anything", "")
    assert venue_agrees("Proceedings of the 2019", "Hydrology")


def test_venue_agrees_needs_half_of_the_shorter_words():
    assert venue_agrees("Alpha Beta Gamma Delta", "Alpha Beta Other Thing")
    assert not venue_agrees("Alpha Beta Gamma Delta", "Alpha Other Thing Else")


def test_candidate_agrees_for_a_matching_work():
    assert candidate_agrees(PAPER, WORK)
    assert candidate_agrees(PAPER, replace(WORK, year=2021))


def test_candidate_disagrees_on_year():
    assert not candidate_agrees(replace(PAPER, year=None), WORK)
    assert not candidate_agrees(PAPER, replace(WORK, year=None))
    assert not candidate_agrees(PAPER, replace(WORK, year=2022))


def test_candidate_disagrees_on_title_author_or_venue():
    assert not candidate_agrees(PAPER, replace(WORK, title="Else"))
    assert not candidate_agrees(PAPER, replace(WORK, authors=("Ann Smith",)))
    assert not candidate_agrees(PAPER, replace(WORK, authors=()))
    assert not candidate_agrees(replace(PAPER, first_surname=""), WORK)
    assert not candidate_agrees(PAPER, replace(WORK, venue="Hydrology"))
