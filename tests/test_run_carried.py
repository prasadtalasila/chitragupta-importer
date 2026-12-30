"""Zotero runs into a papers directory that holds entries from BibTeX files."""

import pytest
from bib_fixture import ENTRY, OTHER, read, write_papers
from click.testing import CliRunner
from run_fixture import OSTRANDER, SMITH, build, row, snapshot

from chitragupta_importer.__main__ import main
from chitragupta_importer.citekeys import parse_citekey_lock
from chitragupta_importer.run import ImportRefused, format_summary, import_zotero

WITH_DOI = {**OSTRANDER, "fields": {**OSTRANDER["fields"], "DOI": "10.1/CAL"}}
A = "zotero:user/AAAA1111"


def lock_of(out):
    return parse_citekey_lock(read(out, "citekeys.lock"))


def old_bib(tmp_path, key, title="Calibrating the digital twin"):
    path = tmp_path / "old.bib"
    path.write_text(f"@article{{{key},\n  title = {{{title}}},\n}}\n", encoding="utf-8")
    return path


def test_entries_are_carried_over_byte_for_byte(tmp_path):
    out = tmp_path / "out"
    write_papers(out, ENTRY, OTHER, pdfs=[("Other&20.pdf", b"%PDF-9")])
    summary = import_zotero(build(tmp_path, SMITH), out)
    text = read(out, "bibliography.bib")
    assert ENTRY in text and OTHER in text and "@article{smith_digital_2020," in text
    assert text.index("Other&20") < text.index("refs2024") < text.index("smith_digital_2020")
    assert summary.carried == 2 and summary.included == 1
    assert not summary.unreferenced
    assert "kept from BibTeX files: 2\n" in format_summary(summary)
    before = snapshot(out)
    import_zotero(tmp_path / "zotero", out)
    assert snapshot(out) == before


def test_new_item_takes_over_the_entry_and_its_citekey(tmp_path):
    out = tmp_path / "out"
    write_papers(out, ENTRY, pdfs=[("refs2024.pdf", b"%PDF-old")])
    summary = import_zotero(build(tmp_path, WITH_DOI), out)
    assert lock_of(out) == {A: "refs2024"}
    assert (out / "files" / "refs2024.pdf").read_bytes() == b"%PDF-1"
    assert read(out, "bibliography.bib").count("@article{") == 1
    assert "year = {2024}" in read(out, "bibliography.bib")
    assert summary.taken_over == ("refs2024",) and summary.carried == 0
    assert "now from the library: refs2024\n" in format_summary(summary)


def test_the_same_pdf_makes_the_same_paper(tmp_path):
    out = tmp_path / "out"
    write_papers(out, ENTRY, pdfs=[("refs2024.pdf", b"%PDF-1")])
    import_zotero(build(tmp_path, OSTRANDER), out)
    assert lock_of(out) == {A: "refs2024"}


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "Calibrating the Digital Twin", "date": "2024"},
        {"title": "Another chapter", "date": "2024", "DOI": "10.1/cal"},
    ],
)
def test_title_or_doi_alone_is_not_the_same_paper(tmp_path, fields):
    out = tmp_path / "out"
    write_papers(out, ENTRY)
    summary = import_zotero(build(tmp_path, {**OSTRANDER, "fields": fields}), out)
    assert lock_of(out)["bib:refs2024"] == "refs2024" and summary.carried == 1


def test_item_with_a_citekey_keeps_it_and_the_entry_becomes_a_rename(tmp_path):
    out = tmp_path / "out"
    lock = ["bib:refs2024\trefs2024\n", f"{A}\tostrander_calib_2024\n"]
    write_papers(out, ENTRY, lock=lock)
    summary = import_zotero(build(tmp_path, WITH_DOI), out)
    assert lock_of(out) == {A: "ostrander_calib_2024", "renamed:refs2024": "refs2024"}
    assert summary.renames == (("refs2024", "ostrander_calib_2024"),)
    text = read(out, "bibliography.bib")
    assert "@comment{cg-renames v1\nrefs2024\tostrander_calib_2024\n}" in text


def test_citekey_of_another_paper_gives_the_item_a_suffix(tmp_path):
    out = tmp_path / "out"
    taken = OTHER.replace("Other&20", "smith_digital_2020")
    write_papers(out, taken)
    import_zotero(build(tmp_path, SMITH), out)
    assert lock_of(out)["zotero:user/BBBB2222"] == "smith_digital_2020-1"
    assert taken in read(out, "bibliography.bib")


def test_entry_removed_by_hand_stays_removed_and_reserved(tmp_path):
    out = tmp_path / "out"
    write_papers(out, lock=["bib:gone\tgone\n"])
    summary = import_zotero(build(tmp_path, SMITH), out)
    assert summary.carried == 0 and lock_of(out)["bib:gone"] == "gone"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (None, "cannot read the bibliography"),
        ("@article{a, title={oops\n", "cannot parse the block at line 1"),
        (OTHER + OTHER, "citekey used twice: Other&20"),
    ],
)
def test_unusable_bibliography_refused(tmp_path, text, message):
    out = tmp_path / "out"
    write_papers(out, ENTRY)
    if text is None:
        (out / "bibliography.bib").unlink()
    else:
        (out / "bibliography.bib").write_text(text, encoding="utf-8")
    before = snapshot(out)
    with pytest.raises(ImportRefused, match=message):
        import_zotero(build(tmp_path, SMITH), out)
    assert snapshot(out) == before


def test_unreadable_pdf_refused(tmp_path, monkeypatch):
    out = tmp_path / "out"
    write_papers(out, ENTRY)

    def refuse(path):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr("chitragupta_importer.normalise.hash_file", refuse)
    with pytest.raises(ImportRefused, match="paper.pdf: cannot read .Permission denied"):
        import_zotero(build(tmp_path, OSTRANDER), out)


def test_bootstrap_after_a_bib_run(tmp_path):
    out = tmp_path / "out"
    write_papers(out, OTHER)
    import_zotero(build(tmp_path, OSTRANDER), out, old_bib(tmp_path, "io2024"))
    assert lock_of(out) == {A: "io2024", "bib:Other&20": "Other&20"}


def test_bootstrap_onto_the_same_paper_takes_it_over(tmp_path):
    out = tmp_path / "out"
    write_papers(out, ENTRY)
    import_zotero(build(tmp_path, WITH_DOI), out, old_bib(tmp_path, "refs2024"))
    assert lock_of(out) == {A: "refs2024"}


@pytest.mark.parametrize(
    ("lock", "entries"),
    [(["bib:clash\tclash\n"], []), (None, [OTHER.replace("Other&20", "clash")])],
)
def test_bootstrap_citekey_for_two_papers_refused(tmp_path, lock, entries):
    out = tmp_path / "out"
    write_papers(out, *entries, lock=lock)
    before = snapshot(out)
    with pytest.raises(ImportRefused, match="'clash' of the existing.*held by bib:clash"):
        import_zotero(build(tmp_path, OSTRANDER), out, old_bib(tmp_path, "clash"))
    assert snapshot(out) == before


def test_bootstrap_dropping_a_citekey_already_reserved(tmp_path):
    out = tmp_path / "out"
    write_papers(out, OTHER, lock=["bib:Other&20\tOther&20\n", "renamed:io-1\tio-1\n"])
    bib = old_bib(tmp_path, "io")
    bib.write_text(bib.read_text() + bib.read_text().replace("{io,", "{io-1,"), encoding="utf-8")
    import_zotero(build(tmp_path, OSTRANDER), out, bib)
    assert lock_of(out) == {A: "io", "bib:Other&20": "Other&20", "renamed:io-1": "io-1"}


@pytest.mark.parametrize("line", [f"{A}\tk\n", "", "renamed:old\told\n"])
def test_bootstrap_still_refuses_a_lock_without_bib_entries_only(tmp_path, line):
    out = tmp_path / "out"
    write_papers(out, lock=["bib:x\tx\n" if A in line else "", line])
    with pytest.raises(ImportRefused, match="bootstrap needs a new citekey lock"):
        import_zotero(build(tmp_path, OSTRANDER), out, old_bib(tmp_path, "io"))


def test_console_shows_the_carried_count(tmp_path):
    out = tmp_path / "out"
    write_papers(out, ENTRY, OTHER)
    args = ["zotero", "--data-dir", str(build(tmp_path, WITH_DOI)), "--out", str(out)]
    result = CliRunner().invoke(main, args)
    assert row(result.output, "kept from BibTeX files", 1)
    assert "now from the library: refs2024" in result.output
