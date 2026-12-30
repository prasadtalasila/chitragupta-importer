"""The user's own PDFs: files directly inside one folder, named by the `file` field.

A BibTeX file is often written by others. The field gives a name to look for in
the folder and nothing else: no path, and nothing a shell would expand.
"""

import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from chitragupta_importer.bibfile import file_parts
from chitragupta_importer.inputs import ImportRefused
from chitragupta_importer.sources.bib.download import (
    CHUNK,
    MAX_BYTES,
    DownloadFailed,
    Keep,
    check_pdf,
    save_pdf,
)

# Path separators, Windows drives and streams, and what a shell expands.
_NOT_IN_A_NAME = re.compile(r"[/\\:$%~*?\[\]{}`!<>|\"]")


@dataclass(frozen=True)
class LocalPdf:
    """A PDF of the user's that has been read once, and its SHA-256."""

    path: Path
    sha256: str


def _pdf_name(value: str) -> str:
    """The first PDF that a `file` field names, as `name` or `desc:name:mime`."""
    for pieces in file_parts(value):
        name = (pieces[1] if len(pieces) == 3 else ":".join(pieces)).strip()
        if name.lower().endswith(".pdf"):
            return name
    raise DownloadFailed("the file field names no PDF")


def _check_name(name: str) -> None:
    """DownloadFailed unless `name` can only be a visible file directly inside a folder."""
    if name.startswith(".") or not name.isprintable() or _NOT_IN_A_NAME.search(name):
        raise DownloadFailed(f"not a plain file name: {name}")


def _open_regular(path: Path) -> BinaryIO:
    """Open a regular file; never a symlink, even one put in its place at the last moment."""
    seen = path.lstat()
    if not stat.S_ISREG(seen.st_mode):
        raise DownloadFailed("not a regular file")
    handle = path.open("rb")
    if not os.path.samestat(seen, os.fstat(handle.fileno())):
        handle.close()
        raise DownloadFailed("replaced while it was opened")
    return handle


def _feed(path: Path, keep: Keep) -> None:
    """Pass the file to `keep` in chunks, within the size limit."""
    size = 0
    with _open_regular(path) as handle:
        while chunk := handle.read(CHUNK):
            size += len(chunk)
            if size > MAX_BYTES:
                raise DownloadFailed("too large")
            keep(chunk)


def read_pdf(path: Path) -> LocalPdf:
    """Read a regular, non-symlinked PDF within the size limit once, for its SHA-256."""
    return LocalPdf(path, check_pdf(lambda keep: _feed(path, keep), lambda _: None))


def save_local(pdf: LocalPdf, dest: Path) -> str:
    """Copy the PDF to `dest`, all or nothing, with every check again; return its SHA-256."""
    return save_pdf(lambda keep: _feed(pdf.path, keep), dest)


class PdfFolder:
    """The folder of the user's PDFs; refused when it overlaps the papers directory `out`."""

    def __init__(self, directory: Path, out: Path) -> None:
        folder, papers = directory.resolve(), out.resolve()
        if folder.is_relative_to(papers) or papers.is_relative_to(folder):
            raise ImportRefused(f"{directory}: overlaps {out}, which this command writes")
        self._folder = folder

    def find(self, fields: Mapping[str, str]) -> LocalPdf | None:
        """The PDF an entry's `file` field names; None without the field.

        DownloadFailed, with the reason, when it cannot be used.
        """
        value = fields.get("file", "").strip()
        if not value:
            return None
        name = _pdf_name(value)
        _check_name(name)
        path = self._folder / name
        try:
            return read_pdf(path)
        except DownloadFailed as failed:
            raise DownloadFailed(f"{failed}: {name}") from None
        except FileNotFoundError:
            raise DownloadFailed(f"not in the PDF folder: {name}") from None
        except OSError as error:
            raise DownloadFailed(f"cannot be read ({error.strerror}): {name}") from None
