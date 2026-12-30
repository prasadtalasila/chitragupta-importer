"""The fields written for a BibTeX entry: the user's own, checked, and OpenAlex's."""

from random import Random

import pytest
from bib_run_fixture import match

from chitragupta_importer.bibfile import parse_bibtex
from chitragupta_importer.sources.bib.metadata import MAX_LENGTH, merged_fields, render


def merged(entry_fields=None, **overrides):
    """The fields and notes of a match."""
    return merged_fields(match(entry_fields, **overrides))


def test_users_values_win_and_openalex_fills_gaps():
    found, notes = merged(
        {"journal": "Mine", "volume": "3"},
        arxiv="2305.07244",
        biblio={"volume": "9", "issue": "2", "first_page": "1", "last_page": "8"},
        primary_location={
            "source": {"display_name": "Theirs", "host_organization_name": "A & B"},
        },
        best_oa_location={"pdf_url": "https://e.org/x.pdf"},
    )
    assert not notes
    assert found["title"] == "Twin Ships"
    assert (found["journal"], found["volume"], found["number"]) == ("Mine", "3", "2")
    assert (found["pages"], found["publisher"]) == ("1--8", r"A \& B")
    assert (found["eprint"], found["archiveprefix"]) == ("2305.07244", "arXiv")
    assert found["doi"] == "10.1000/w1"
    assert found["oa_url"] == "https://example.org/a.pdf"
    assert found["pdf_url"] == "https://e.org/x.pdf"


def test_openalex_fills_a_bare_entry():
    found, _ = merged({"author": None, "year": None}, biblio={"first_page": "7", "last_page": "7"})
    assert found["author"] == "Ada Lovelace and Bob Byron"
    assert (found["year"], found["pages"], found["journal"]) == ("2020", "7", "A Journal")


def test_own_eprint_of_another_archive_is_kept():
    found, _ = merged({"eprint": "hal-01", "archiveprefix": "HAL"})
    assert (found["eprint"], found["archiveprefix"]) == ("hal-01", "HAL")


def test_fields_off_the_list_are_not_copied():
    hostile = {
        "file": "x:/etc/passwd:application/pdf",
        "cg-collections": "x",
        "crossref": "y",
        "oa_url": "https://evil.example",
        "pdf_url": "https://evil.example",
    }
    match_ = match(hostile, open_access=None)
    text = render("k", match_, merged_fields(match_)[0])
    assert "evil" not in text and "passwd" not in text and "crossref" not in text
    assert text.count("file = ") == 1


@pytest.mark.parametrize(
    "value",
    [
        r"\input{/etc/passwd}",
        r"\write18{rm -rf x}",
        "^^5cinput{x}",
        r"a} , file = {x",
        r"\catcode`\@=0",
        "50% off",
        r"\csname input\endcsname",
        r"\def\x{\x}\x",
    ],
)
def test_unsafe_latex_is_written_as_plain_text(value):
    match_ = match({"note": value})
    fields, notes = merged_fields(match_)
    assert notes == ("note: written as plain text (unsafe LaTeX)",)
    parsed = parse_bibtex(render("k", match_, fields))
    assert not parsed.failed and not parsed.others
    assert [e["ID"] for e in parsed.entries] == ["k"]
    assert parsed.entries[0]["file"].startswith("Full Text PDF:files/k.pdf")
    note = parsed.entries[0]["note"]
    commands = ("\\input", "\\write", "\\catcode", "\\csname", "\\def", "^^", " %")
    assert not any(command in note for command in commands)


@pytest.mark.parametrize(
    "value",
    [
        r"A \{}, file={files/victim.pdf}, x={\}",
        r"A \{\{}} @comment{cg-renames v1 a b} @misc{z, y={\}\}",
        r"A \{\{}} @article{victim, title={V}} @misc{z, y={\}\}",
    ],
)
def test_escaped_braces_cannot_end_the_field(value):
    match_ = match({"note": value})
    parsed = parse_bibtex(render("k", match_, merged_fields(match_)[0]))
    assert [e["ID"] for e in parsed.entries] == ["k"]
    assert not parsed.others and not parsed.failed
    assert parsed.entries[0]["file"].startswith("Full Text PDF:files/k.pdf")


def test_no_mix_of_hostile_fragments_ends_the_entry():
    fragments = ["{", "}", r"\{", r"\}", "\\", '"', ",", "=", "%", "^^5c", "@comment{", "@misc{z,"]
    fragments += ["file = {x}", r"\'", r"\url{", r"\url{a%}", "\n", " ", "a", "$", r"\_"]
    names = ("title", "note", "url", "doi", "author", "journal", "eprint", "month")
    random = Random(7)
    for _ in range(1500):
        values = {n: "".join(random.choices(fragments, k=random.randint(1, 8))) for n in names}
        location = {"source": {"display_name": values["note"]}}
        work = {"title": values["journal"], "primary_location": location, "doi": values["title"]}
        match_ = match(values, open_access={"oa_url": f"http://e.org/{values['url']}"}, **work)
        parsed = parse_bibtex(render("k", match_, merged_fields(match_)[0]))
        assert [e["ID"] for e in parsed.entries] == ["k"], values
        assert not parsed.others and not parsed.failed, values
        assert parsed.entries[0]["file"] == "Full Text PDF:files/k.pdf:application/pdf", values


@pytest.mark.parametrize("doi", [r"10.1000/\input{x}", "10.1000/^^5cinput"])
def test_openalex_doi_with_a_command_is_dropped(doi):
    assert "doi" not in merged(doi=f"https://doi.org/{doi}")[0]
    assert merged({"doi": "10.1000/own"}, doi=f"https://doi.org/{doi}")[0]["doi"] == "10.1000/own"


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ("Taylor & Francis", r"Taylor \& Francis"),
        (r"Taylor \& Francis", r"Taylor \& Francis"),
        (r"See \url{https://e.org/?a=1&b=2} & more", r"See \url{https://e.org/?a=1&b=2} \& more"),
    ],
)
def test_bare_ampersand_is_escaped_outside_an_address(value, written):
    found, notes = merged({"publisher": value})
    assert found["publisher"] == written and not notes


def test_hostile_openalex_text_is_escaped():
    found, _ = merged(
        {"journal": None},
        primary_location={"source": {"display_name": "\\input{x}}\n@comment{y"}},
    )
    assert "\\input" not in found["journal"] and "\n" not in found["journal"]


@pytest.mark.parametrize(
    ("url", "written"),
    [
        ("https://e.org/a_b", "https://e.org/a_b"),
        ("https://e.org/^^5cinput", "https://e.org/%5E%5E5cinput"),
        (r"https://e.org/\input{x}", None),
        ("javascript:alert(1)", None),
        ("file:///etc/passwd", None),
    ],
)
def test_links_hold_only_http_addresses(url, written):
    found, notes = merged({"url": url})
    assert found.get("url") == written
    assert ("url: dropped (not an http address)" in notes) is (written is None)
    assert merged(open_access={"oa_url": url})[0].get("oa_url") == written


@pytest.mark.parametrize(("name", "limit"), [("note", 2_000), ("abstract", 20_000)])
def test_long_fields_are_dropped(name, limit):
    assert name in merged({name: "a" * limit})[0]
    found, notes = merged({name: "a" * (limit + 1)})
    assert name not in found
    assert notes == (f"{name}: dropped (over {limit:,} characters)",)


def test_long_author_list_is_kept_up_to_its_own_limit():
    assert len(merged({"author": "a" * 100_000})[0]["author"]) == 100_000


def test_long_openalex_value_is_dropped():
    found, _ = merged(best_oa_location={"pdf_url": "https://e.org/" + "a" * MAX_LENGTH})
    assert "pdf_url" not in found


@pytest.mark.parametrize(
    ("value", "written"),
    [("5", "may"), ("sept", "sep"), ("{June}", "jun"), ("Dec.", "dec"), ("13", None), ("ma", None)],
)
def test_month_becomes_a_macro_or_is_dropped(value, written):
    match_ = match({"month": value})
    fields, notes = merged_fields(match_)
    assert fields.get("month") == written
    assert bool(notes) is (written is None)
    assert (f"month = {written}," in render("k", match_, fields)) is (written is not None)


def test_missing_booktitle_is_noted_and_not_invented():
    found, notes = merged({"entry_type": "inproceedings"})
    assert "booktitle" not in found and "journal" not in found
    assert notes == ("booktitle: missing",)


def test_unknown_entry_type_becomes_misc():
    match_ = match({"entry_type": "software"})
    assert render("k", match_, {}).startswith("@software{k,")
    match_ = match({"entry_type": "string"})
    assert render("k", match_, {}).startswith("@misc{k,")
