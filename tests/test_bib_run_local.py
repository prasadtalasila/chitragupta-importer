"""BibTeX runs that use the user's own PDFs."""

import hashlib

import pytest
from bib_run_fixture import NOT_FOUND, World, bibtex, openalex_work, pdf, results
from download_fixture import PDF
from network_fixture import json_response

OWN = b"%PDF-1.4 mine"
SHA = hashlib.sha256(OWN).hexdigest()
KNOWN = bibtex(doi="10.1000/w1", file="ship.pdf")
THESIS = bibtex("thesis", "phdthesis", title="Fog", school="AU", file="fog.pdf")


@pytest.fixture(name="world")
def world_fixture(tmp_path):
    """OpenAlex knows one paper and has its PDF; the folder has that paper and a thesis."""
    pdfs = tmp_path / "pdfs"
    pdfs.mkdir()
    (pdfs / "ship.pdf").write_bytes(OWN)
    (pdfs / "fog.pdf").write_bytes(b"%PDF-1.4 fog")
    api = {
        "doi:10.1000/w1": json_response(openalex_work("W1", publisher="P")),
        "doi:10.1000/a": NOT_FOUND,
        "doi:10.1000/b": NOT_FOUND,
        "title.search": results(),
    }
    return World(tmp_path, api, {"W1.pdf": pdf()}, pdf_dir=pdfs)


def test_own_pdf_comes_before_openalex(world):
    summary = world.run(KNOWN)
    assert summary.sources == [("ada2020", "local")]
    assert summary.notes == ["ada2020: check that ship.pdf is this paper"]
    assert world.tree()["files/ada2020.pdf"] == OWN
    assert world.read("pdfs.lock") == f"ada2020\tlocal\t{SHA}\n"
    assert not world.opener.calls
    assert not any("downloading" in line for line in world.progress)
    assert "ship.pdf" not in world.read() and str(world.root) not in world.read()
    assert (world.pdf_dir / "ship.pdf").read_bytes() == OWN


def test_paper_openalex_does_not_know_is_kept(world):
    summary = world.run(THESIS)
    assert summary.sources == [("thesis", "local")] and not summary.left_out
    assert summary.notes[0] == "thesis: not in OpenAlex; only your own fields are used"
    assert "@phdthesis{thesis,\n" in world.read() and "school = {AU}" in world.read()


def test_biblatex_date_and_journal_are_kept_for_an_unknown_paper(world):
    world.run(bibtex(title="Fog", year=None, date="2019-05", journaltitle="J", file="fog.pdf"))
    assert "year = {2019}" in world.read() and "journal = {J}" in world.read()


def test_entry_without_a_title_is_left_out(world):
    summary = world.run(bibtex(title=None, file="fog.pdf"))
    assert summary.left_out == [("ada2020", "no match")]


def test_unusable_pdf_is_noted_and_openalex_asked(world):
    (world.root / "secret.pdf").write_bytes(b"%PDF-secret")
    summary = world.run(
        bibtex(doi="10.1000/w1", file="../secret.pdf"),
        bibtex("fog", title="Fog", file="gone.pdf"),
    )
    assert summary.sources == [("ada2020", "openalex")]
    assert summary.left_out == [("fog", "no match")]
    assert summary.notes == [
        "ada2020: your PDF is not used: not a plain file name: ../secret.pdf",
        "fog: your PDF is not used: not in the PDF folder: gone.pdf",
    ]
    assert world.tree()["files/ada2020.pdf"] == PDF


def test_without_the_option_the_field_is_ignored(world):
    world.pdf_dir = None
    summary = world.run(KNOWN)
    assert summary.sources == [("ada2020", "openalex")] and not summary.notes


def test_second_run_changes_nothing(world):
    world.run(KNOWN, THESIS)
    before = world.tree()
    assert world.run(KNOWN, THESIS).count("kept") == 2
    assert world.tree() == before


def test_copy_stays_when_the_option_is_left_out_later(world):
    world.run(KNOWN)
    world.pdf_dir = None
    assert world.run(KNOWN).sources == [("ada2020", "kept")]


def test_own_pdf_replaces_a_downloaded_one(world):
    world.run(bibtex(doi="10.1000/w1"))
    assert world.run(KNOWN).sources == [("ada2020", "local")]
    assert world.tree()["files/ada2020.pdf"] == OWN


def test_new_scan_of_an_unknown_paper_keeps_its_citekey(world):
    world.run(THESIS)
    (world.pdf_dir / "fog.pdf").write_bytes(b"%PDF-1.4 better scan")
    assert world.run(THESIS).sources == [("thesis", "local")]
    assert world.tree()["files/thesis.pdf"] == b"%PDF-1.4 better scan"
    assert "thesis-1" not in world.read()


def test_new_pdf_with_another_doi_is_another_paper(world):
    world.run(bibtex("thesis", title="Fog", doi="10.1000/a", file="fog.pdf"))
    world.run(bibtex("thesis", title="Fog", doi="10.1000/b", file="ship.pdf"))
    assert "{thesis-1," in world.read()


def test_entry_removed_by_hand_gets_its_citekey_back(world):
    world.run(THESIS)
    (world.out / "bibliography.bib").write_text("", encoding="utf-8")
    world.run(THESIS)
    assert "{thesis," in world.read()


def test_one_pdf_under_two_titles_is_two_papers(world):
    summary = world.run(THESIS, bibtex("mist", title="Mist", file="fog.pdf"))
    assert len(summary.sources) == 2 and not summary.skipped


def test_one_pdf_and_title_twice_is_one_paper(world):
    summary = world.run(THESIS, bibtex("again", title="Fog", file="fog.pdf"))
    assert summary.skipped == [("again", "same paper as thesis")]


def test_unknown_papers_are_not_one_paper(world):
    other = bibtex("other", title="Fog", author="Else, Eve", file="ship.pdf")
    assert len(world.run(THESIS, other).sources) == 2


def test_dry_run_checks_the_pdf_and_writes_nothing(world):
    assert world.run(KNOWN, dry_run=True).sources == [("ada2020", "local")]
    assert not world.out.exists()


def test_pdf_that_changes_before_the_copy_is_left_out(world, monkeypatch):
    real = world.tools

    def tools():
        made = real()
        check = made.finder.check_titles

        def then_break(matches):
            check(matches)
            (world.pdf_dir / "fog.pdf").write_bytes(b"<html>")

        monkeypatch.setattr(made.finder, "check_titles", then_break)
        return made

    world.tools = tools
    assert world.run(THESIS).left_out == [("thesis", "local: not a PDF")]
    assert "files/thesis.pdf" not in world.tree()
