"""Zotero runs drop the PDF lock lines that no longer describe a PDF of a BibTeX file."""

import pytest
from bib_fixture import ENTRY, OTHER, read, write_papers
from run_fixture import OSTRANDER, SMITH, build, snapshot
from test_bib_and_zotero import ADA, NO_DOI, SHIPS, make_world

from chitragupta_importer.run import ImportRefused, import_zotero

A = "zotero:user/AAAA1111"
WITH_DOI = {**OSTRANDER, "fields": {**OSTRANDER["fields"], "DOI": "10.1/CAL"}}


def test_line_of_a_replaced_pdf_is_removed(tmp_path):
    world = make_world(tmp_path)
    world.run(ADA)
    assert "ada2020\topenalex:W1\t" in world.read("pdfs.lock")
    import_zotero(build(tmp_path, SHIPS), world.out)
    assert world.read("pdfs.lock") == ""
    assert world.run(ADA).skipped == [("ada2020", "already from the library, as ada2020")]


def test_line_of_the_same_pdf_stays_and_still_names_the_paper(tmp_path):
    # Only the PDF ties the item to the entry: it has no DOI and one author fewer.
    world = make_world(tmp_path)
    world.run(ADA)
    before = world.read("pdfs.lock")
    item = {**NO_DOI, "pdfs": [("paper.pdf", b"%PDF-openalex")]}
    assert import_zotero(build(tmp_path, item), world.out).taken_over == ("ada2020",)
    assert world.read("pdfs.lock") == before
    assert world.run(ADA).skipped == [("ada2020", "already from the library, as ada2020")]


def test_line_of_a_renamed_entry_is_removed_and_its_pdf_reported(tmp_path):
    out = tmp_path / "out"
    lock = ["bib:refs2024\trefs2024\n", f"{A}\tostrander_calib_2024\n"]
    write_papers(out, ENTRY, lock=lock, pdfs=[("refs2024.pdf", b"%PDF-old")])
    (out / "pdfs.lock").write_text("refs2024\tlocal\t00\n", encoding="utf-8")
    summary = import_zotero(build(tmp_path, WITH_DOI), out)
    assert read(out, "pdfs.lock") == ""
    assert summary.unreferenced == ("refs2024.pdf",) and (out / "files/refs2024.pdf").exists()


def test_other_lines_stay_and_an_unchanged_lock_is_not_written(tmp_path):
    # `new` was downloaded by a run that failed before it wrote the citekey lock.
    out = tmp_path / "out"
    write_papers(out, ENTRY, OTHER)
    text = "new\tarxiv:2305.07244\t00\n\nrefs2024\tlocal\t00\n"
    (out / "pdfs.lock").write_text(text, encoding="utf-8")
    import_zotero(build(tmp_path, SMITH), out)
    assert read(out, "pdfs.lock") == text


def test_dry_run_and_malformed_lock_change_nothing(tmp_path):
    out = tmp_path / "out"
    write_papers(out, ENTRY)
    (out / "pdfs.lock").write_text("refs2024\tlocal\t00\n", encoding="utf-8")
    data = build(tmp_path, WITH_DOI)
    before = snapshot(out)
    import_zotero(data, out, dry_run=True)
    assert snapshot(out) == before
    (out / "pdfs.lock").write_text("broken\n", encoding="utf-8")
    before = snapshot(out)
    with pytest.raises(ImportRefused, match="pdfs.lock: malformed"):
        import_zotero(data, out)
    assert snapshot(out) == before
