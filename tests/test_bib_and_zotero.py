"""One papers directory fed by a Zotero library and a BibTeX file, in either order."""

from bib_run_fixture import World, bibtex, openalex_work, pdf
from network_fixture import json_response
from run_fixture import build

from chitragupta_importer.run import import_zotero

SHIPS = {
    "key": "AAAA1111",
    "fields": {"title": "Twin Ships", "date": "2020", "DOI": "10.1000/w1"},
    "creators": [("Lovelace", "Ada", "author")],
    "pdfs": [("paper.pdf", b"%PDF-zotero")],
}
NO_DOI = {**SHIPS, "fields": {"title": "Twin Ships", "date": "2020"}}
ADA = bibtex(doi="10.1000/w1")
OWNER = "zotero:user/AAAA1111"


def make_world(tmp_path):
    """A network that knows one paper."""
    return World(
        tmp_path,
        {"doi:10.1000/w1": json_response(openalex_work("W1"))},
        {"W1.pdf": pdf(b"%PDF-openalex")},
    )


def test_bib_skips_a_paper_zotero_has(tmp_path):
    world = make_world(tmp_path)
    import_zotero(build(tmp_path, SHIPS), world.out)
    before = world.tree()
    summary = world.run(ADA)
    assert summary.skipped == [("ada2020", "already from the library, as lovelace_twin_2020")]
    assert not world.opener.calls
    assert world.tree() == before


def test_zotero_takes_over_a_paper_from_the_bib_file(tmp_path):
    world = make_world(tmp_path)
    world.run(ADA)
    summary = import_zotero(build(tmp_path, SHIPS), world.out)
    assert summary.taken_over == ("ada2020",)
    assert world.read("citekeys.lock") == f"{OWNER}\tada2020\n"
    assert world.tree()["files/ada2020.pdf"] == b"%PDF-zotero"
    before = world.tree()
    assert world.run(ADA).skipped == [("ada2020", "already from the library, as ada2020")]
    assert world.tree() == before


def test_html_in_a_zotero_title_does_not_hide_the_paper(tmp_path):
    world = make_world(tmp_path)
    title = "Growth of <i>E. coli</i>"
    fields = {**SHIPS["fields"], "title": title}
    world.api["doi:10.1000/w1"] = json_response(openalex_work("W1", title=title))
    import_zotero(build(tmp_path, {**SHIPS, "fields": fields}), world.out)
    summary = world.run(bibtex(title=r"Growth of \textit{E. coli}", doi="10.1000/w1"))
    assert len(summary.skipped) == 1 and not summary.sources


def test_zotero_key_differs_by_more_than_case_from_a_bib_key(tmp_path):
    world = make_world(tmp_path)
    world.run(bibtex("Lovelace_Other_2020", doi="10.1000/w1"))
    other = {**SHIPS, "fields": {"title": "Other", "date": "2020"}}
    import_zotero(build(tmp_path, other), world.out)
    assert f"{OWNER}\tlovelace_other_2020-1\n" in world.read("citekeys.lock")
    assert world.tree()["files/Lovelace_Other_2020.pdf"] == b"%PDF-openalex"


def test_same_title_without_a_shared_identifier_is_noted(tmp_path):
    world = make_world(tmp_path)
    import_zotero(build(tmp_path, NO_DOI), world.out)
    summary = world.run(ADA)
    assert (
        "ada2020: has the title of lovelace_twin_2020, but no shared DOI or arXiv ID"
        in summary.notes
    )
    assert OWNER in world.read("citekeys.lock") and "bib:ada2020" in world.read("citekeys.lock")


def test_zoteros_citekey_gives_the_bib_entry_a_suffix(tmp_path):
    world = make_world(tmp_path)
    import_zotero(build(tmp_path, NO_DOI), world.out)
    summary = world.run(bibtex("lovelace_twin_2020", doi="10.1000/w1"))
    key = "lovelace_twin_2020-1"
    assert f"lovelace_twin_2020: written as {key}, since another paper has its key" in summary.notes
    assert world.tree()["files/lovelace_twin_2020.pdf"] == b"%PDF-zotero"
    assert world.tree()[f"files/{key}.pdf"] == b"%PDF-openalex"
    before = world.tree()
    import_zotero(tmp_path / "zotero", world.out)
    assert world.tree() == before
