"""Reading every PDF of a folder, in separate processes: one bad file stops no other."""

from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path

from chitragupta_importer.sources.bib.download import DownloadFailed
from chitragupta_importer.sources.bib.local_pdf import read_pdf

_CRASHED = "the PDF reader stopped on this file"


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


def _result(future: Future) -> Result:
    error = future.exception()
    if isinstance(error, BrokenProcessPool):
        return _CRASHED
    return future.result() if error is None else f"cannot be read ({error})"


def _alone(reader: Reader, path: Path) -> Result:
    """Read one PDF in a process of its own, to tell which one stops it."""
    with ProcessPoolExecutor(1) as pool:
        return _result(pool.submit(reader, path))


def read_folder(folder: Path, reader: Reader = read_one) -> list[tuple[Path, Result]]:
    """Each visible `.pdf` directly in `folder`, by name, with its fields or a reason."""
    paths = sorted(
        path
        for path in folder.iterdir()
        if path.suffix.lower() == ".pdf" and not path.name.startswith(".") and not path.is_dir()
    )
    with ProcessPoolExecutor() as pool:
        futures = [pool.submit(reader, path) for path in paths]
    results = [_result(future) for future in futures]
    # A crash fails every file still waiting, so those are read again one by one.
    return [
        (path, _alone(reader, path) if result == _CRASHED else result)
        for path, result in zip(paths, results, strict=True)
    ]
