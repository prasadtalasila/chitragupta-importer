"""The `pdfs` command."""

import sys

from click.testing import CliRunner
from pdf_fixture import write_pdf

from chitragupta_importer.__main__ import main
from chitragupta_importer.sources.pdf import cli
from chitragupta_importer.sources.pdf.report import PdfSummary


def _run(tmp_path, *extra):
    pdfs = tmp_path / "in"
    pdfs.mkdir(exist_ok=True)
    if not (pdfs / "a.pdf").exists():
        write_pdf(pdfs / "a.pdf", "Boiler Manual")
    (pdfs / "bad.pdf").write_bytes(b"no")
    args = ["pdfs", "--pdf-dir", str(pdfs), "--out", str(tmp_path / "papers"), *extra]
    return CliRunner().invoke(main, args)


def test_prints_counts_and_the_entries_to_check(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    result = _run(tmp_path)

    assert result.exit_code == 0, result.output
    assert "a.pdf -> noauthor_boil_nodate: check the title (from page)" in result.output
    assert "left out: bad.pdf (not a PDF)" in result.output
    assert (tmp_path / "papers" / "bibliography.bib").exists()


def test_dry_run_says_so_and_lists_what_it_skips(tmp_path):
    _run(tmp_path)
    result = _run(tmp_path, "--dry-run")

    assert "dry run: nothing written" in result.output
    assert "skipped: a.pdf (same PDF as noauthor_boil_nodate)" in result.output


def test_without_pymupdf_it_says_how_to_install_it(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pymupdf", None)
    result = _run(tmp_path)

    assert result.exit_code == 1
    assert "pip install 'chitragupta-importer[pdf]'" in result.output


def test_a_refusal_exits_one(tmp_path):
    (tmp_path / "files").mkdir()
    args = ["pdfs", "--pdf-dir", str(tmp_path / "files"), "--out", str(tmp_path)]
    result = CliRunner().invoke(main, args)

    assert result.exit_code == 1 and "overlaps" in result.output


def test_the_time_limit_can_be_set(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(
        cli, "import_pdfs", lambda *_, **kwargs: seen.append(kwargs) or PdfSummary()
    )

    _run(tmp_path)
    _run(tmp_path, "--timeout", "90")

    assert [kwargs["timeout"] for kwargs in seen] == [15, 90]


def test_a_time_limit_of_nothing_is_refused(tmp_path):
    result = _run(tmp_path, "--timeout", "0")

    assert result.exit_code == 2 and "--timeout" in result.output
