"""The `bib` command: the key check, output, refusals and the dry-run cache."""

import io

import pytest
from bib_run_fixture import bibtex, openalex_work, pdf
from click.testing import CliRunner
from download_fixture import FakeOpener
from network_fixture import FakeClock, FakeTransport, json_response
from rich.console import Console

from chitragupta_importer import __main__ as cli
from chitragupta_importer.network.client import Counts
from chitragupta_importer.sources.bib import tools
from chitragupta_importer.sources.bib.report import (
    BibSummary,
    download_estimate,
    print_bib_summary,
)


@pytest.fixture(name="run")
def run_fixture(tmp_path, monkeypatch):
    """Runs the command over a network that knows one paper."""
    transport = FakeTransport({"doi:10.1000/w1": json_response(openalex_work("W1"))})
    monkeypatch.setenv("OPENALEX_API_KEY", "SECRET")
    monkeypatch.setattr(tools, "urllib_transport", transport)
    monkeypatch.setattr(tools, "urllib_open", FakeOpener({"W1.pdf": pdf()}))
    monkeypatch.setattr(tools, "SystemClock", FakeClock)
    bib = tmp_path / "refs.bib"
    bib.write_text(bibtex(doi="10.1000/w1"), encoding="utf-8")

    def run(*args):
        command = ["bib", "--bib", str(bib), "--out", str(tmp_path / "papers"), *args]
        return CliRunner().invoke(cli.main, command), transport

    return run


def test_imports_and_prints_a_summary(run, tmp_path):
    result, _ = run()
    assert result.exit_code == 0, result.output
    assert "[1/1] ada2020" in result.output
    assert "PDF from OpenAlex" in result.output
    assert "OpenAlex does not say which version" in result.output
    assert "SECRET" not in result.output
    assert all(b"SECRET" not in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())


def test_dry_run_writes_nothing_then_reads_the_cache(run, tmp_path):
    result, _ = run("--dry-run")
    assert result.exit_code == 0, result.output
    assert "dry run: nothing written" in result.output
    assert not (tmp_path / "papers").exists()
    run()
    before = len(run()[1].calls)
    assert len(run("--dry-run")[1].calls) == before


def test_missing_key_is_refused(run, monkeypatch, tmp_path):
    monkeypatch.delenv("OPENALEX_API_KEY")
    result, _ = run()
    assert result.exit_code == 1
    assert "Error: OPENALEX_API_KEY is not set" in result.output
    assert not (tmp_path / "papers").exists()


def test_dry_run_cache_keeps_responses_in_memory(tmp_path):
    cache = tools.DryRunCache(tmp_path / "cache", FakeClock().now)
    cache.put("key", 200, b"body")
    assert cache.get("key", tools.timedelta(days=1)) == (200, b"body")
    assert cache.get("other", tools.timedelta(days=1)) is None
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize(("count", "time"), [(3, "30 seconds"), (30, "5 minutes")])
def test_estimate_gives_the_approximate_time(count, time):
    assert download_estimate(count, 0, 10.0).endswith(f"about {time}")


def test_summary_lists_every_entry_to_check_without_control_characters():
    summary = BibSummary(
        sources=[("a", "arxiv")],
        left_out=[("b\x1b[2J", "no match")],
        skipped=[("c", "same paper as a")],
        notes=["d: retracted"],
        unwritten_renames={"e:1": "e_1"},
        unreferenced=("f.pdf",),
        counts=Counts(search=1),
    )
    console = Console(width=80, record=True, file=io.StringIO())
    print_bib_summary(summary, console)
    text = console.export_text()
    for line in (
        "left out: b[2J (no match)",
        "skipped: c (same paper as a)",
        "d: retracted",
        "renamed citekey, change it in drafts by hand: e:1 -> e_1",
        "unreferenced file: f.pdf",
    ):
        assert f"\n{line}\n" in text
    assert "\x1b" not in text and "which version" not in text


def test_own_pdf_folder(run, tmp_path):
    folder = tmp_path / "pdfs"
    folder.mkdir()
    (folder / "ship.pdf").write_bytes(b"%PDF-1.4 mine")
    (tmp_path / "refs.bib").write_text(bibtex(doi="10.1000/w1", file="ship.pdf"), encoding="utf-8")
    result, _ = run("--pdf-dir", str(folder))
    assert result.exit_code == 0, result.output
    assert "your own PDF" in result.output and "check that ship.pdf" in result.output


def test_pdf_folder_overlapping_out_is_refused(run, tmp_path):
    result, _ = run("--pdf-dir", str(tmp_path))
    assert result.exit_code == 1
    assert "overlaps" in result.output
    assert not (tmp_path / "papers").exists()
