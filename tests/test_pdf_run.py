"""The `pdfs` import run: only entries that clash with nothing are added."""

import shutil

import pytest
from pdf_fixture import write_pdf

from chitragupta_importer.bibfile import parse_bibtex
from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.plan import WriteFailed
from chitragupta_importer.sources.bib.papers import Papers
from chitragupta_importer.sources.pdf.run import import_pdfs


@pytest.fixture(name="dirs")
def _dirs(tmp_path):
    pdfs = tmp_path / "in"
    pdfs.mkdir()
    return pdfs, tmp_path / "papers"


def _entries(out):
    return {e["ID"]: e for e in parse_bibtex((out / "bibliography.bib").read_text()).entries}


def _tree(out):
    return {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def test_adds_an_entry_and_links_its_pdf(dirs):
    pdfs, out = dirs
    write_pdf(pdfs / "a [1].pdf", title="Twin Ships & 50%", author="Ada Lovelace",
              creationDate="D:20200101")  # fmt: skip

    summary = import_pdfs(pdfs, out)

    ((key, entry),) = _entries(out).items()
    assert summary.added == [("a [1].pdf", key)] and key == "lovelace_twin_2020"
    assert entry["title"] == r"Twin Ships \& 50\%" and entry["ENTRYTYPE"] == "misc"
    assert entry["file"] == f"Full Text PDF:files/{key}.pdf:application/pdf"
    assert (out / "files" / f"{key}.pdf").read_bytes() == (pdfs / "a [1].pdf").read_bytes()
    assert (out / "citekeys.lock").read_text() == f"bib:{key}\t{key}\n"
    assert (out / "pdfs.lock").read_text().startswith(f"{key}\tlocal\t")
    assert not summary.check


def test_a_second_run_adds_nothing_and_keeps_hand_edits(dirs):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", title="Twin Ships")
    import_pdfs(pdfs, out)
    bib = out / "bibliography.bib"
    bib.write_text(bib.read_text().replace("Twin Ships", "Edited by hand"))
    (pdfs / "a.pdf").rename(pdfs / "renamed.pdf")
    before = _tree(out)

    summary = import_pdfs(pdfs, out)

    assert not summary.added and _tree(out) == before
    assert summary.skipped == [("renamed.pdf", "same PDF as noauthor_twin_nodate")]


EXISTING = """@article{mine,
  title={Twin Ships},   author = {Lovelace, Ada}, year = {2020},
  doi = {10.1000/MINE}
}
"""


@pytest.mark.parametrize(
    "made, reason",
    [
        ({"title": "Other", "small": "doi:10.1000/mine"}, "same DOI as mine"),
        ({"title": "twin ships!", "author": "Ada Lovelace", "creationDate": "D:20200101"},
         "same title, authors and year as mine"),
        ({"title": "Twin Ships"}, "same title as mine"),
    ],
)  # fmt: skip
def test_a_pdf_that_clashes_with_an_entry_is_skipped(dirs, made, reason):
    pdfs, out = dirs
    out.mkdir()
    (out / "bibliography.bib").write_text(EXISTING)
    write_pdf(pdfs / "a.pdf", **made)

    summary = import_pdfs(pdfs, out)

    assert summary.skipped == [("a.pdf", reason)] and not summary.added
    assert (out / "bibliography.bib").read_text() == EXISTING
    assert not (out / "files").exists()


def test_existing_entries_keep_their_text_and_a_taken_citekey_gets_a_suffix(dirs):
    pdfs, out = dirs
    out.mkdir()
    existing = "@misc{noauthor_fog_nodate,\n  title={Other},   note = {kept as written}\n}"
    (out / "bibliography.bib").write_text(existing + "\n")
    write_pdf(pdfs / "a.pdf", title="Fog")

    summary = import_pdfs(pdfs, out)

    assert summary.added == [("a.pdf", "noauthor_fog_nodate-1")]
    assert existing in (out / "bibliography.bib").read_text()


def test_two_new_pdfs_are_checked_against_each_other(dirs):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", title="Fog")
    shutil.copy(pdfs / "a.pdf", pdfs / "b.pdf")
    write_pdf(pdfs / "c.pdf", title="FOG")

    summary = import_pdfs(pdfs, out)

    assert [name for name, _ in summary.added] == ["a.pdf"]
    assert summary.skipped == [
        ("b.pdf", "same PDF as noauthor_fog_nodate"),
        ("c.pdf", "same title as noauthor_fog_nodate"),
    ]


def test_a_stray_pdf_is_not_overwritten(dirs):
    pdfs, out = dirs
    (out / "files").mkdir(parents=True)
    stray = out / "files" / "noauthor_fog_nodate.pdf"
    stray.write_bytes(b"%PDF-stray")
    write_pdf(pdfs / "a.pdf", title="Fog")

    summary = import_pdfs(pdfs, out)

    assert summary.added == [("a.pdf", "noauthor_fog_nodate-1")]
    assert stray.read_bytes() == b"%PDF-stray"


def test_a_dry_run_writes_nothing_and_lists_guessed_titles(dirs):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", "Boiler Manual")
    (pdfs / "bad.pdf").write_bytes(b"no")

    summary = import_pdfs(pdfs, out, dry_run=True)

    assert not out.exists() and summary.dry_run
    assert summary.check == [("a.pdf", "title from page")]
    assert summary.left_out == [("bad.pdf", "not a PDF")]


def test_a_run_with_nothing_to_add_writes_nothing(dirs):
    pdfs, out = dirs
    assert not import_pdfs(pdfs, out).added and not out.exists()


def test_a_pdf_folder_inside_the_papers_directory_is_refused(tmp_path):
    (tmp_path / "files").mkdir()
    with pytest.raises(ImportRefused, match="overlaps"):
        import_pdfs(tmp_path / "files", tmp_path)


def test_a_pdf_that_goes_away_before_it_is_copied_is_left_out(dirs, monkeypatch):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", title="Fog")
    from chitragupta_importer.sources.pdf import run

    real = run.read_folder

    def read_then_delete(folder, **kwargs):
        results = real(folder, **kwargs)
        (folder / "a.pdf").write_bytes(b"changed")
        return results

    monkeypatch.setattr(run, "read_folder", read_then_delete)

    summary = import_pdfs(pdfs, out)

    assert summary.left_out == [("a.pdf", "not a PDF")] and not summary.added


def test_a_title_without_letters_or_digits_clashes_with_nothing_by_title(dirs):
    pdfs, out = dirs
    out.mkdir()
    (out / "bibliography.bib").write_text("@misc{odd,\n  title = {???}\n}\n")
    write_pdf(pdfs / "a.pdf", "Fog")

    assert [name for name, _ in import_pdfs(pdfs, out).added] == ["a.pdf"]


def test_a_failed_write_is_reported(dirs, monkeypatch):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", title="Fog")

    def fail(*_args):
        raise OSError(28, "No space left on device", str(out))

    monkeypatch.setattr(Papers, "write", fail)

    with pytest.raises(WriteFailed, match="No space left"):
        import_pdfs(pdfs, out)
