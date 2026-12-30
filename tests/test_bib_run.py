"""BibTeX runs end to end, over a scripted network."""

import pytest
from bib_run_fixture import World, bibtex, feed, openalex_work, pdf, results
from download_fixture import PDF, reply
from network_fixture import json_response

from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.network.transport import Response
from chitragupta_importer.plan import WriteFailed
from chitragupta_importer.sources.bib import papers as papers_module
from chitragupta_importer.sources.bib.finder import NO_PDF
from chitragupta_importer.sources.bib.openalex_pdf import ALLOWANCE_SPENT

ID = "2305.07244"
SPENT = {"retry_after": "70000", "x_ratelimit_remaining_usd": "0"}
ADA = bibtex(doi="10.1000/w1")
BOAT = bibtex("boat", title="Boats", doi="10.1000/w2")
WHALE = bibtex("whale", title="Whales", doi="10.1000/w3")


@pytest.fixture(name="world")
def world_fixture(tmp_path):
    """Three works: one at OpenAlex, one at arXiv only, one with no PDF."""
    return World(
        tmp_path,
        {
            "doi:10.1000/w1": json_response(openalex_work("W1")),
            "doi:10.1000/w2": json_response(
                openalex_work("W2", title="Boats", pdf=False, arxiv=ID)
            ),
            "doi:10.1000/w3": json_response(openalex_work("W3", title="Whales", pdf=False)),
            "title.search": results(),
        },
        {
            "W1.pdf": pdf(),
            "api/query": lambda: feed(x2305_07244="Boats"),
            f"pdf/{ID}": pdf(b"%PDF-boats"),
        },
    )


def test_fresh_directory(world):
    unknown = bibtex("nobody", title="Unknown")
    summary = world.run(ADA, BOAT, WHALE, unknown)
    assert summary.sources == [("ada2020", "openalex"), ("boat", "arxiv")]
    assert summary.left_out == [("nobody", "no match"), ("whale", NO_PDF)]
    assert sorted(world.tree()) == [
        "bibliography.bib",
        "citekeys.lock",
        "files/ada2020.pdf",
        "files/boat.pdf",
        "pdfs.lock",
    ]
    assert world.tree()["files/ada2020.pdf"] == PDF
    assert "file = {Full Text PDF:files/boat.pdf:application/pdf}" in world.read()
    assert world.read("citekeys.lock") == "bib:ada2020\tada2020\nbib:boat\tboat\n"
    assert not summary.notes
    assert world.progress == [
        "matching 4 entries with OpenAlex",
        "downloading 2 PDFs: 1 from OpenAlex ($0.01), 1 from arXiv; about 20 seconds",
        "[1/2] ada2020",
        "[2/2] boat",
    ]


def test_second_run_downloads_and_changes_nothing(world):
    world.run(ADA, BOAT)
    before = world.tree()
    summary = world.run(ADA, BOAT)
    assert world.tree() == before
    assert not world.opener.calls
    assert summary.count("kept") == 2


def test_later_file_adds_and_never_removes(world):
    world.run(ADA)
    first = world.read()
    world.run(BOAT)
    assert first.strip() in world.read() and "{boat," in world.read()


def test_changed_pdf_is_downloaded_again(world):
    world.run(ADA)
    (world.out / "files" / "ada2020.pdf").write_bytes(b"broken")
    assert world.run(ADA).count("openalex") == 1
    assert world.tree()["files/ada2020.pdf"] == PDF


def test_dry_run_downloads_and_writes_nothing(world):
    summary = world.run(ADA, BOAT, WHALE, dry_run=True)
    assert summary.dry_run and len(summary.sources) == 2
    assert not world.out.exists()
    assert all("pdf" not in url for url in world.opener.urls)


def test_spent_allowance_writes_what_there_is_and_resumes(world):
    second = json_response(openalex_work("W4", title="Fish"))
    world.api["doi:10.1000/w4"] = second
    world.files["W4.pdf"] = reply(status=429, **SPENT)
    fish = bibtex("fish", title="Fish", doi="10.1000/w4")
    summary = world.run(ADA, fish)
    assert summary.left_out == [("fish", ALLOWANCE_SPENT)]
    assert "{ada2020," in world.read() and "{fish," not in world.read()
    world.files["W4.pdf"] = pdf()
    summary = world.run(ADA, fish)
    assert summary.sources == [("ada2020", "kept"), ("fish", "openalex")]


def test_run_that_fails_to_write_is_resumed(world, monkeypatch):
    real = papers_module.atomic_write

    def full_disk(path, text):
        if path.name == "bibliography.bib":
            raise OSError("disk full")
        real(path, text)

    monkeypatch.setattr(papers_module, "atomic_write", full_disk)
    with pytest.raises(WriteFailed, match="disk full"):
        world.run(ADA)
    monkeypatch.undo()
    assert world.run(ADA).sources == [("ada2020", "kept")]
    assert not world.opener.calls


def test_leftover_pdf_of_another_paper_is_not_reused(world):
    world.run(ADA)
    for name in ("bibliography.bib", "citekeys.lock"):
        (world.out / name).unlink()
    world.api["doi:10.1000/w4"] = json_response(openalex_work("W4", title="Fish"))
    world.files["W4.pdf"] = pdf(b"%PDF-fish")
    summary = world.run(bibtex(title="Fish", doi="10.1000/w4"))
    assert summary.sources == [("ada2020", "openalex")]
    assert world.tree()["files/ada2020.pdf"] == b"%PDF-fish"


def test_duplicates_in_the_file_keep_the_first(world):
    again = bibtex("again", doi="10.1000/w1")
    summary = world.run(ADA, again)
    assert summary.skipped == [("again", "same paper as ada2020")]
    assert "{again," not in world.read() and "again" not in world.read("citekeys.lock")


def test_two_entries_that_find_one_existing_entry(world):
    # The bibliography links W1 and W2, which the works themselves do not.
    world.run(ADA)
    text = world.read().replace(
        "title = {Twin Ships}", f"title = {{Twin Ships}},\n\teprint = {{{ID}}}"
    )
    (world.out / "bibliography.bib").write_text(text, encoding="utf-8")
    world.api["doi:10.1000/w2"] = json_response(openalex_work("W2", arxiv=ID))
    summary = world.run(ADA, bibtex("other", doi="10.1000/w2"))
    assert summary.skipped == [("other", "same paper as ada2020")]


def test_renamed_citekey_is_recorded(world):
    old = "x" * 31
    summary = world.run(bibtex(old, doi="10.1000/w1"))
    assert f"renamed citekey: {old} -> lovelace_twin_2020" in summary.notes
    assert world.read("renames.lock") == f"{old}\tlovelace_twin_2020\n"
    assert "@comment{cg-renames" in world.read()
    before = world.tree()
    world.run(bibtex(old, doi="10.1000/w1"))
    assert world.tree() == before


def test_unsafe_citekey_is_left_for_the_user_to_rename(world):
    summary = world.run(bibtex("../../x", doi="10.1000/w1"))
    assert summary.unwritten_renames == {"../../x": "lovelace_twin_2020"}
    assert "files/lovelace_twin_2020.pdf" in world.tree()
    assert [p.name for p in world.root.iterdir()].count("x") == 0


def test_notes_name_what_to_check(world):
    world.api["doi:10.1000/w2"] = json_response(
        openalex_work("W2", title="Boats", pdf=False, is_retracted=True)
    )
    boat = bibtex("boat", title="Boats", doi="10.1000/w2", eprint=ID, journal="J")
    summary = world.run(boat, "@article{broken, title = {x\n")
    assert summary.notes[0].startswith("refs.bib: cannot read the block at line ")
    assert summary.notes[1:] == [
        "boat: retracted, according to OpenAlex",
        "boat: arXiv ID taken from the BibTeX file",
        "boat: the PDF is the arXiv version; page numbers may differ",
    ]


def test_choice_between_versions_is_noted(world):
    versions = [openalex_work("W1", pdf=False), openalex_work("W5", publication_year=2021)]
    world.api["title.search"] = results(*versions)
    world.files["W5.pdf"] = pdf()
    summary = world.run(bibtex())
    assert summary.sources == [("ada2020", "openalex")]
    assert summary.notes == [
        "ada2020: OpenAlex lists it more than once; used the 2021 version (10.1000/w5);"
        " journal not filled in, since this article is not the version cited"
    ]


def test_openalex_failure_refuses_the_run(world):
    world.api["doi:10.1000/w1"] = Response(403, {}, b"")
    with pytest.raises(ImportRefused, match="OpenAlex request failed: .*rerun to resume"):
        world.run(ADA)
    assert not world.out.exists()


def test_symlinked_files_directory_is_refused_before_any_request(world):
    world.out.mkdir()
    (world.root / "elsewhere").mkdir()
    (world.out / "files").symlink_to(world.root / "elsewhere")
    with pytest.raises(ImportRefused):
        world.run(ADA)
    assert not world.opener.calls and not world.client.transport.calls


def test_input_inside_the_papers_directory_is_refused(world):
    world.root = world.root / "papers"
    world.root.mkdir()
    with pytest.raises(ImportRefused, match="is inside"):
        papers_module.read_input(world.root / "bibliography.bib", world.root)


def test_unreadable_input_is_refused(tmp_path):
    bib = tmp_path / "x.bib"
    bib.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ImportRefused, match="cannot read the BibTeX file"):
        papers_module.read_input(bib, tmp_path / "papers")
