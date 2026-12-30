"""PDFs from OpenAlex and arXiv, arXiv titles, and the PDF lock."""

import pytest
from download_fixture import PDF, downloader, is_closed, reply

from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.sources.bib.arxiv import ArxivPdfs
from chitragupta_importer.sources.bib.download import DownloadFailed, HostClosed
from chitragupta_importer.sources.bib.openalex_pdf import OpenAlexPdfs
from chitragupta_importer.sources.bib.pdf_lock import PdfRecord, format_pdf_lock, parse_pdf_lock

FEED = """<feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2305.07244v2</id><title>Digital Twin\n  as a Service</title></entry>
<entry><id>http://arxiv.org/abs/cs/0101001v1</id><title>Old one</title></entry>
</feed>"""


def test_openalex_sends_the_key_in_a_header_only(tmp_path):
    loader, opener = downloader({"W12.pdf": reply()})
    OpenAlexPdfs(loader, "SECRET").save("W12", tmp_path / "k.pdf")
    assert (tmp_path / "k.pdf").read_bytes() == PDF
    url, headers = opener.calls[0]
    assert url == "https://content.openalex.org/works/W12.pdf"
    assert headers["Authorization"] == "Bearer SECRET"


@pytest.mark.parametrize("work_id", ["", "12", "W12/../x", "W12\n", "W1?x", "W\u0661"])
def test_malformed_work_id_is_not_requested(tmp_path, work_id):
    loader, opener = downloader({})
    with pytest.raises(DownloadFailed, match="not an OpenAlex work ID"):
        OpenAlexPdfs(loader, "k").save(work_id, tmp_path / "k.pdf")
    assert not opener.calls


def test_openalex_redirect_is_rejected_and_the_key_goes_nowhere_else(tmp_path):
    loader, opener = downloader({"W1.pdf": reply(b"", 302, location="https://arxiv.org/x")})
    with pytest.raises(DownloadFailed, match="rejected redirect"):
        OpenAlexPdfs(loader, "k").save("W1", tmp_path / "k.pdf")
    assert len(opener.calls) == 1


SPENT = {"x_ratelimit_remaining_usd": "0.004", "x_ratelimit_prepaid_remaining_usd": "0"}


@pytest.mark.parametrize(
    ("answer", "error", "message"),
    [
        (reply(b"", 404), DownloadFailed, r"HTTP 404"),
        (reply(b"", 401), ImportRefused, r"HTTP 401.*OPENALEX_API_KEY"),
        (reply(b"", 403), ImportRefused, r"HTTP 403.*OPENALEX_API_KEY"),
        (reply(b"", 429, retry_after="70000"), HostClosed, "allowance spent"),
        (reply(b"", 429, retry_after="70000", **SPENT), HostClosed, "allowance spent"),
        (
            reply(b"", 429, retry_after="99", x_ratelimit_remaining_usd="0.8"),
            DownloadFailed,
            "HTTP 429",
        ),
        (
            reply(b"", 429, retry_after="99", x_ratelimit_remaining_usd="?"),
            HostClosed,
            "allowance spent",
        ),
    ],
)
def test_openalex_failures(tmp_path, answer, error, message):
    loader, _ = downloader({"W1.pdf": answer})
    with pytest.raises(error, match=message) as raised:
        OpenAlexPdfs(loader, "SECRET").save("W1", tmp_path / "k.pdf")
    assert "SECRET" not in str(raised.value) and is_closed(answer)
    assert not list(tmp_path.iterdir())


def test_arxiv_gets_no_key(tmp_path):
    loader, opener = downloader({"pdf/2305.07244": reply(), "W1.pdf": reply()})
    OpenAlexPdfs(loader, "SECRET").save("W1", tmp_path / "a.pdf")
    ArxivPdfs(loader).save("2305.07244", tmp_path / "b.pdf")
    url, headers = opener.calls[1]
    assert url == "https://export.arxiv.org/pdf/2305.07244"
    assert headers == {"User-Agent": "chitragupta-importer"}


@pytest.mark.parametrize("paper_id", ["", "../x", "2305.07244v2", "2305.07244\n", "a/b", "x&y=1"])
def test_malformed_arxiv_id_is_not_requested(tmp_path, paper_id):
    loader, opener = downloader({})
    arxiv = ArxivPdfs(loader)
    with pytest.raises(DownloadFailed, match="not an arXiv ID"):
        arxiv.save(paper_id, tmp_path / "k.pdf")
    arxiv.fetch_titles([paper_id])
    assert not opener.calls


@pytest.mark.parametrize(
    ("status", "error", "message"),
    [(403, HostClosed, "arXiv refused"), (404, DownloadFailed, "HTTP 404")],
)
def test_arxiv_failures(tmp_path, status, error, message):
    loader, _ = downloader({"pdf": reply(b"", status)})
    with pytest.raises(error, match=message):
        ArxivPdfs(loader).save("cs/0101001", tmp_path / "k.pdf")


def test_arxiv_titles():
    loader, opener = downloader({"api/query": lambda: reply(FEED.encode())})
    arxiv = ArxivPdfs(loader)
    arxiv.fetch_titles(["2305.07244", "cs/0101001", "2305.99999"])
    arxiv.fetch_titles(["2305.07244", "2305.99999"])
    assert len(opener.calls) == 1
    assert "id_list=2305.07244,2305.99999,cs/0101001" in opener.urls[0]
    assert arxiv.agrees("2305.07244", "{Digital Twin} as a service")
    assert not arxiv.agrees("2305.07244", "Something else")
    assert not arxiv.agrees("2305.99999", "Any") and not arxiv.agrees("1", "")


def test_arxiv_titles_are_asked_for_in_batches():
    loader, opener = downloader({"api/query": lambda: reply(FEED.encode())})
    ArxivPdfs(loader).fetch_titles([f"2305.{n:05d}" for n in range(51)])
    assert len(opener.calls) == 2


def test_unreadable_arxiv_feed():
    loader, _ = downloader({"api/query": reply(b"<feed")})
    with pytest.raises(DownloadFailed, match="unreadable arXiv reply"):
        ArxivPdfs(loader).fetch_titles(["2305.07244"])


def test_pdf_lock_round_trip(tmp_path):
    pdf = tmp_path / "k.pdf"
    pdf.write_bytes(b"x")
    records = {
        "b": PdfRecord(
            "arxiv:cs/0101001", "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881"
        ),
        "a": PdfRecord("openalex:W1", "00"),
    }
    text = format_pdf_lock(records)
    assert text.startswith("a\topenalex:W1\t00\nb\tarxiv:cs/0101001\t")
    assert parse_pdf_lock(text + "\n") == records
    assert records["b"].identifier == ("arxiv", "cs/0101001")
    assert records["b"].holds(pdf) and not records["a"].holds(pdf)
    assert not records["b"].holds(tmp_path / "gone.pdf")
    with pytest.raises(ValueError, match="line 1"):
        parse_pdf_lock("a\tb\n")
