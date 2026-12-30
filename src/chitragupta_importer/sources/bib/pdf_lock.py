"""The PDF lock: where each PDF of a BibTeX run came from, and its hash."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from chitragupta_importer.identity import Identifier
from chitragupta_importer.normalise import hash_file

LOCAL = "local"


@dataclass(frozen=True)
class PdfRecord:
    """One PDF lock line: the source, `openalex:W…`, `arxiv:…` or `local`, and the SHA-256."""

    source: str
    sha256: str

    @property
    def identifier(self) -> Identifier:
        """An identifier of the paper: the source, or the hash of a local PDF."""
        kind, _, value = self.source.partition(":")
        return ("pdf", self.sha256) if kind == LOCAL else (kind, value)

    def holds(self, pdf: Path) -> bool:
        """Whether `pdf` is the file this line records, unchanged."""
        return pdf.is_file() and hash_file(pdf) == self.sha256


def parse_pdf_lock(text: str) -> dict[str, PdfRecord]:
    """Read PDF lock text into citekey -> record; ValueError if malformed."""
    records = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            fields = line.split("\t")
            if len(fields) != 3:
                raise ValueError(f"line {number}: expected <citekey><tab><source><tab><SHA-256>")
            records[fields[0]] = PdfRecord(fields[1], fields[2])
    return records


def format_pdf_lock(records: Mapping[str, PdfRecord]) -> str:
    """Write the PDF lock as tab-separated lines sorted by citekey."""
    return "".join(f"{k}\t{records[k].source}\t{records[k].sha256}\n" for k in sorted(records))
