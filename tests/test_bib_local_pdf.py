"""Which file of the user's PDF folder a `file` field may name."""

import hashlib
import os

import pytest
from download_fixture import PDF

from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.sources.bib import local_pdf
from chitragupta_importer.sources.bib.download import DownloadFailed
from chitragupta_importer.sources.bib.local_pdf import LocalPdf, PdfFolder, save_local

SHA = hashlib.sha256(PDF).hexdigest()


@pytest.fixture(name="pdfs")
def pdfs_fixture(tmp_path):
    """A folder with one PDF, and a private PDF outside it."""
    folder = tmp_path / "pdfs"
    folder.mkdir()
    (folder / "ship.pdf").write_bytes(PDF)
    (tmp_path / "private.pdf").write_bytes(PDF)
    return folder


def find(folder, value):
    """What the folder finds for a `file` field."""
    return PdfFolder(folder, folder.parent / "papers").find({"file": value})


@pytest.mark.parametrize(
    "value",
    [
        "ship.pdf",
        " ship.pdf ",
        ":ship.pdf:PDF",
        "Full Text PDF:ship.pdf:application/pdf",
        "Snapshot:page.html:text/html;Full Text:ship.pdf:application/pdf",
        "ship.pdf;other.pdf",
    ],
)
def test_a_plain_name_is_found(pdfs, value):
    assert find(pdfs, value) == LocalPdf(pdfs.resolve() / "ship.pdf", SHA)


def test_escapes_in_the_name_are_read(pdfs):
    (pdfs / "Ünï & co_1 (2).PDF").write_bytes(PDF)
    assert find(pdfs, r"Ünï \& co\_1 (2).PDF").sha256 == SHA


@pytest.mark.parametrize("fields", [{}, {"file": ""}, {"file": " "}])
def test_no_file_field_is_no_pdf(pdfs, fields):
    assert PdfFolder(pdfs, pdfs.parent / "papers").find(fields) is None


@pytest.mark.parametrize(
    "name",
    [
        "../private.pdf",
        "./ship.pdf",
        "sub/ship.pdf",
        "{outside}/private.pdf",
        "file://{outside}/private.pdf",
        "https://example.org/ship.pdf",
        r"..\\private.pdf",
        r"C\:\\ship.pdf",
        "C:ship.pdf",
        "~ship.pdf",
        "$HOME.pdf",
        r"\$HOME.pdf",
        "${HOME}.pdf",
        "$(id).pdf",
        "`id`.pdf",
        "%USERPROFILE%.pdf",
        "*.pdf",
        "shi?.pdf",
        "[s]hip.pdf",
        "{ship,x}.pdf",
        "!x.pdf",
        ".pdf",
        "..pdf",
        "ship\x00.pdf",
        "a\x1b[2J.pdf",
    ],
)
def test_anything_but_a_plain_name_is_refused(pdfs, name):
    # Even when such a file exists in the folder.
    (pdfs / "sub").mkdir()
    (pdfs / "sub" / "ship.pdf").write_bytes(PDF)
    for made in ("~ship.pdf", "$HOME.pdf", "*.pdf", ".pdf"):
        (pdfs / made).write_bytes(PDF)
    with pytest.raises(DownloadFailed, match="not a plain file name"):
        find(pdfs, name.replace("{outside}", str(pdfs.parent)))


@pytest.mark.parametrize("value", ["page.html", "ship", "Text:ship:application/pdf"])
def test_field_without_a_pdf_name(pdfs, value):
    with pytest.raises(DownloadFailed, match="names no PDF"):
        find(pdfs, value)


def test_missing_file(pdfs):
    with pytest.raises(DownloadFailed, match="not in the PDF folder: gone.pdf"):
        find(pdfs, "gone.pdf")


@pytest.mark.parametrize("target", ["../private.pdf", "ship.pdf"])
def test_symlink_is_refused_wherever_it_leads(pdfs, target):
    (pdfs / "link.pdf").symlink_to(target)
    with pytest.raises(DownloadFailed, match="not a regular file: link.pdf"):
        find(pdfs, "link.pdf")


def test_pipe_and_directory_are_refused(pdfs):
    os.mkfifo(pdfs / "pipe.pdf")
    (pdfs / "dir.pdf").mkdir()
    for name in ("pipe.pdf", "dir.pdf"):
        with pytest.raises(DownloadFailed, match="not a regular file"):
            find(pdfs, name)


def test_file_swapped_between_the_check_and_the_opening(pdfs):
    class Swapping(type(pdfs)):
        """A path that becomes a symlink just after it is looked at."""

        def lstat(self):
            seen = super().lstat()
            self.unlink()
            self.symlink_to("../private.pdf")
            return seen

    pdf = LocalPdf(Swapping(pdfs / "ship.pdf"), SHA)
    with pytest.raises(DownloadFailed, match="replaced while it was opened"):
        save_local(pdf, pdfs.parent / "copy.pdf")
    assert not (pdfs.parent / "copy.pdf").exists()


@pytest.mark.parametrize("data", [b"", b"%PD", b"<html>"])
def test_other_content_is_refused(pdfs, data):
    (pdfs / "x.pdf").write_bytes(data)
    with pytest.raises(DownloadFailed, match="not a PDF: x.pdf"):
        find(pdfs, "x.pdf")


def test_large_file_is_refused(pdfs, monkeypatch):
    monkeypatch.setattr(local_pdf, "MAX_BYTES", len(PDF) - 1)
    with pytest.raises(DownloadFailed, match="too large: ship.pdf"):
        find(pdfs, "ship.pdf")


def test_unreadable_file(pdfs, monkeypatch):
    def denied(*_):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(local_pdf, "_open_regular", denied)
    with pytest.raises(DownloadFailed, match=r"cannot be read \(Permission denied\): ship.pdf"):
        find(pdfs, "ship.pdf")


@pytest.mark.parametrize("out", ["pdfs", "pdfs/papers", ".", "link"])
def test_folder_overlapping_the_papers_directory_is_refused(pdfs, out):
    (pdfs.parent / "link").symlink_to(pdfs)
    with pytest.raises(ImportRefused, match="overlaps"):
        PdfFolder(pdfs, pdfs.parent / out)
