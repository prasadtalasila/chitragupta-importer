"""The example in `bib-files/` that the README tells people to try."""

from pathlib import Path

import pytest

from chitragupta_importer.bibfile import parse_bibtex
from chitragupta_importer.sources.bib.download import DownloadFailed
from chitragupta_importer.sources.bib.local_pdf import PdfFolder

EXAMPLE = Path(__file__).parent.parent / "bib-files"
USED = {
    "lecun2015": "deep-learning.pdf",
    "vaswani2017": "attention.pdf",
    "nobody2020": "lantern thesis (2020).pdf",
}
REFUSED = {
    "shannon1948": "not a plain file name",
    "hochreiter1997": "not a regular file",
    "krizhevsky2017": "not a PDF",
    "dijkstra1959": "not a plain file name",
}


def test_example_uses_and_refuses_what_it_says(tmp_path):
    parsed = parse_bibtex((EXAMPLE / "refs.bib").read_text(encoding="utf-8"))
    entries = {entry["ID"]: entry for entry in parsed.entries}
    assert not parsed.failed and entries.keys() == USED.keys() | REFUSED.keys()
    folder = PdfFolder(EXAMPLE / "source-pdfs", tmp_path / "papers")
    for citekey, name in USED.items():
        found = folder.find(entries[citekey])
        assert found is not None and found.path.name == name
    for citekey, reason in REFUSED.items():
        with pytest.raises(DownloadFailed, match=reason):
            folder.find(entries[citekey])
