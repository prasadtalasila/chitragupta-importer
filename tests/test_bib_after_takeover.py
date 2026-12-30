"""A later BibTeX run knows a paper Zotero took over by its PDF alone, from the PDF lock."""

import pytest
from bib_run_fixture import bibtex
from run_fixture import build
from test_bib_and_zotero import ADA, NO_DOI, make_world

from chitragupta_importer.run import import_zotero

DOWNLOADED = b"%PDF-openalex"
OWN = b"%PDF-mine"


def with_pdf(data):
    """The Zotero item without a DOI and with one author fewer, so that only its PDF tells."""
    return {**NO_DOI, "pdfs": [("paper.pdf", data)]}


def take_over(world, tmp_path, pdf, later):
    """Zotero takes over the entry by `pdf`; in a second run its PDF is `later`."""
    for name, data in (("first", pdf), ("second", later)):
        (tmp_path / name).mkdir()
        import_zotero(build(tmp_path / name, with_pdf(data)), world.out)


@pytest.mark.parametrize("later", [DOWNLOADED, b"%PDF-annotated"])
def test_downloaded_paper_is_known(tmp_path, later):
    world = make_world(tmp_path)
    world.run(ADA)
    lock = world.read("pdfs.lock")
    take_over(world, tmp_path, DOWNLOADED, later)
    assert world.read("pdfs.lock") == lock
    assert world.run(ADA).skipped == [("ada2020", "already from the library, as ada2020")]


def test_own_pdf_is_known(tmp_path):
    world = make_world(tmp_path)
    world.pdf_dir = tmp_path / "pdfs"
    world.pdf_dir.mkdir()
    (world.pdf_dir / "a.pdf").write_bytes(OWN)
    entry = bibtex(doi="10.1000/w1", file="a.pdf")
    world.run(entry)
    take_over(world, tmp_path, OWN, b"%PDF-annotated")
    assert world.run(entry).skipped == [("ada2020", "already from the library, as ada2020")]
