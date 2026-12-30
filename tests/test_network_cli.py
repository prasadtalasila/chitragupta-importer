"""The `network` command: options, the key check, the summary and refusals."""

from pathlib import Path

import pytest
from click.testing import CliRunner
from network_fixture import FakeClock, FakeTransport, json_response, work_json

from chitragupta_importer import __main__ as cli
from chitragupta_importer.network import console as network_console
from chitragupta_importer.network.client import Counts
from chitragupta_importer.network.run import NetworkSummary
from chitragupta_importer.run import BIBLIOGRAPHY

ENTRY = (
    "@article{a,\n  title = {A title},\n  author = {Ada, Lovelace},\n"
    "  year = {2020},\n  journal = {J},\n  doi = {10.1/w1},\n}\n"
)
RESPONSES = {
    "doi:10.1/w1": json_response(work_json("W1", referenced_works=[])),
    "cites:W1": json_response({"results": []}),
}
MISSING_KEY = (
    "Error: OPENALEX_API_KEY is not set; get a free key at https://openalex.org/settings/api"
)


@pytest.fixture(name="papers")
def papers_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A papers directory with a bibliography, a fake transport and no real waiting."""
    (tmp_path / BIBLIOGRAPHY).write_text(ENTRY, encoding="utf-8")
    monkeypatch.setenv("OPENALEX_API_KEY", "SECRET")
    monkeypatch.setattr(network_console, "urllib_transport", FakeTransport(dict(RESPONSES)))
    monkeypatch.setattr(network_console, "SystemClock", FakeClock)
    return tmp_path


def run(*args: str):
    return CliRunner().invoke(cli.main, ["network", *args])


def test_help_lists_options():
    result = run("--help")
    assert result.exit_code == 0
    for option in (
        "--out",
        "--max-cited",
        "--max-citing",
        "--max-citing-per-paper",
        "--max-newest-citing",
        "--min-links",
        "--request-interval",
        "--refresh",
        "--mailto",
    ):
        assert option in result.output
    assert "OPENALEX_API_KEY" in cli.main.epilog.plain


def test_missing_key_refused(papers, monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY")
    result = run("--out", str(papers))
    assert result.exit_code == 1
    assert MISSING_KEY in result.output


def test_blank_key_refused(papers, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "  ")
    assert run("--out", str(papers)).exit_code == 1


def test_runs_and_prints_summary(papers):
    result = run("--out", str(papers), "--mailto", "me@example.org")
    assert result.exit_code == 0, result.output
    assert "Citation network" in result.output
    assert "SECRET" not in result.output
    assert (papers / "citation-network.gexf").exists()


def test_request_interval_below_one_rejected(papers):
    result = run("--out", str(papers), "--request-interval", "0.5")
    assert result.exit_code == 2


def test_refusal_exits_1(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "SECRET")
    result = run("--out", str(tmp_path))
    assert result.exit_code == 1
    assert "Error: no bibliography.bib" in result.output


def test_summary_table_and_unmatched_citekeys():
    summary = NetworkSummary(
        matched={"doi": 2, "search": 1},
        unmatched={"no-match": [f"k{i}" for i in range(7)]},
        rewrites=1,
        seen=(10, 20),
        kept=(3, 4),
        nodes=9,
        edges=12,
        counts=Counts(single=2, list=10, search=3, cache_hits=5, remaining="$1.50"),
        newest=17,
    )
    from rich.console import Console  # pylint: disable=import-outside-toplevel

    console = Console(width=100, record=True)
    network_console.print_network_summary(summary, console)
    text = console.export_text()
    assert "$0.0040" in text
    assert "1.50" in text
    assert "17" in text
    assert "k4" in text
    assert "k5" not in text


def test_summary_lists_the_same_work_holder():
    summary = NetworkSummary(
        matched={},
        unmatched={"same-work": ["k"]},
        rewrites=0,
        seen=(0, 0),
        kept=(0, 0),
        nodes=1,
        edges=0,
        counts=Counts(),
        same_work={"k": "h"},
    )
    from rich.console import Console  # pylint: disable=import-outside-toplevel

    console = Console(width=100, record=True)
    network_console.print_network_summary(summary, console)
    assert "unmatched (same-work): k (same work as h)" in console.export_text()
