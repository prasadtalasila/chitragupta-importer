"""Which source a PDF comes from, and why an entry goes without."""

import pytest
from bib_run_fixture import feed, match, pdf
from download_fixture import PDF, downloader, reply

from chitragupta_importer.sources.bib.arxiv import REFUSED, ArxivPdfs
from chitragupta_importer.sources.bib.finder import NO_PDF, TITLE_DIFFERS, NoPdf, PdfFinder
from chitragupta_importer.sources.bib.openalex_pdf import ALLOWANCE_SPENT, OpenAlexPdfs

ID = "2305.07244"
SAME = {"x2305_07244": "Twin Ships"}
SPENT = {"retry_after": "70000", "x_ratelimit_remaining_usd": "0"}


def finder(script):
    """A PdfFinder over scripted replies, and its opener."""
    loader, opener = downloader(script)
    return PdfFinder(OpenAlexPdfs(loader, "k"), ArxivPdfs(loader)), opener


def test_openalex_is_first(tmp_path):
    found, opener = finder({"W1.pdf": pdf()})
    paper = match(arxiv=ID)
    assert found.expected(paper) == "openalex"
    assert found.fetch(paper, tmp_path / "k.pdf").source == "openalex:W1"
    assert (tmp_path / "k.pdf").read_bytes() == PDF
    assert len(opener.calls) == 1


def test_arxiv_follows_a_failure_at_openalex(tmp_path):
    found, _ = finder({"W1.pdf": reply(status=404), "api/query": feed(**SAME), f"pdf/{ID}": pdf()})
    assert found.fetch(match(arxiv=ID), tmp_path / "k.pdf").source == f"arxiv:{ID}"


def test_both_reasons_are_given(tmp_path):
    found, _ = finder(
        {"W1.pdf": reply(status=404), "api/query": feed(**SAME), "pdf/": reply(status=404)}
    )
    with pytest.raises(NoPdf, match=r"openalex: .*404.*; arxiv: .*404"):
        found.fetch(match(arxiv=ID), tmp_path / "k.pdf")
    assert not list(tmp_path.iterdir())


def test_arxiv_only_paper(tmp_path):
    found, opener = finder({"api/query": feed(**SAME), "pdf/": pdf()})
    paper = match(arxiv=ID, pdf=False)
    found.check_titles([paper, match()])
    assert found.expected(paper) == "arxiv"
    assert found.fetch(paper, tmp_path / "k.pdf").source == f"arxiv:{ID}"
    assert len(opener.calls) == 2


def test_other_title_at_arxiv_gives_no_pdf(tmp_path):
    found, _ = finder({"api/query": feed(x2305_07244="Something else")})
    paper = match(arxiv=ID, pdf=False)
    with pytest.raises(NoPdf, match=TITLE_DIFFERS):
        found.expected(paper)
    with pytest.raises(NoPdf, match=TITLE_DIFFERS):
        found.fetch(paper, tmp_path / "k.pdf")


def test_id_named_by_the_user_needs_no_title_check(tmp_path):
    found, opener = finder({"pdf/": pdf()})
    paper = match({"eprint": ID}, arxiv=ID, pdf=False)
    found.check_titles([paper])
    assert found.expected(paper) == "arxiv"
    found.fetch(paper, tmp_path / "k.pdf")
    assert len(opener.calls) == 1


def test_no_source_has_it(tmp_path):
    found, opener = finder({})
    with pytest.raises(NoPdf, match=NO_PDF):
        found.expected(match(pdf=False))
    with pytest.raises(NoPdf, match=NO_PDF):
        found.fetch(match(pdf=False), tmp_path / "k.pdf")
    assert not opener.calls


def test_failed_title_lookup_is_asked_again_per_paper():
    found, _ = finder({"api/query": [reply(status=404), feed(**SAME)]})
    paper = match(arxiv=ID, pdf=False)
    found.check_titles([paper])
    assert found.expected(paper) == "arxiv"


def test_arxiv_refusal_ends_its_requests_only(tmp_path):
    found, opener = finder({"api/query": reply(status=403), "W1.pdf": pdf()})
    paper = match(arxiv=ID, pdf=False)
    found.check_titles([paper])
    with pytest.raises(NoPdf, match=REFUSED):
        found.expected(paper)
    assert found.fetch(match(), tmp_path / "k.pdf").source == "openalex:W1"
    assert len(opener.calls) == 2


def test_spent_allowance_does_not_fall_back_to_arxiv(tmp_path):
    found, opener = finder({"W1.pdf": reply(status=429, **SPENT)})
    for _ in range(2):
        with pytest.raises(NoPdf, match=ALLOWANCE_SPENT):
            found.fetch(match(arxiv=ID), tmp_path / "k.pdf")
    assert len(opener.calls) == 1
