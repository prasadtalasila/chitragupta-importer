"""Reading every PDF of a folder, in separate processes: one bad file stops no other."""

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from queue import SimpleQueue

from chitragupta_importer.sources.bib.download import DownloadFailed
from chitragupta_importer.sources.bib.local_pdf import read_pdf
from chitragupta_importer.sources.pdf.worker import Worker

DEFAULT_TIMEOUT = 15


@dataclass(frozen=True)
class Found:
    """What one PDF says about itself, and its SHA-256."""

    fields: dict[str, str]
    title_source: str
    sha256: str


Result = Found | str
Reader = Callable[[Path], Result]


def read_one(path: Path) -> Result:
    """The PDF's fields, or why it is left out."""
    try:
        sha256 = read_pdf(path).sha256
    except DownloadFailed as reason:
        return str(reason)
    except OSError as error:
        return f"cannot be read ({error.strerror})"
    # PyMuPDF is an optional dependency, so it is imported only when a PDF is read.
    from chitragupta_importer.sources.pdf.fields import describe

    found = describe(path)
    return Found(found.fields, found.title_source, sha256)


def _read_all(paths: list[Path], reader: Reader, timeout: float) -> list[Result]:
    """Read the PDFs side by side, a process per CPU."""
    count = max(1, min(os.cpu_count() or 1, len(paths)))
    workers = [Worker(reader) for _ in range(count)]
    idle = SimpleQueue()
    for worker in workers:
        idle.put(worker)

    def read(path: Path) -> Result:
        worker = idle.get()
        try:
            return worker.read(path, timeout)
        finally:
            idle.put(worker)

    try:
        with ThreadPoolExecutor(count) as threads:
            return list(threads.map(read, paths))
    finally:
        for worker in workers:
            worker.close()


def read_folder(
    folder: Path, reader: Reader = read_one, timeout: float = DEFAULT_TIMEOUT
) -> list[tuple[Path, Result]]:
    """Each visible `.pdf` directly in `folder`, by name, with its fields or a reason."""
    paths = sorted(
        path
        for path in folder.iterdir()
        if path.suffix.lower() == ".pdf" and not path.name.startswith(".") and not path.is_dir()
    )
    return list(zip(paths, _read_all(paths, reader, timeout), strict=True))
