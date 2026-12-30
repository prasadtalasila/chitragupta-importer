"""Reading every PDF of a folder, one process each."""

import os
import time
from multiprocessing import Pipe
from threading import Thread

from pdf_fixture import write_pdf

from chitragupta_importer.sources.pdf import extract
from chitragupta_importer.sources.pdf.extract import read_folder, read_one
from chitragupta_importer.sources.pdf.worker import serve


def _crash_on_b(path):
    if path.name == "b.pdf":
        os._exit(1)
    return read_one(path)


def _fail(_path):
    raise RuntimeError("boom")


def test_each_pdf_is_read_or_has_a_reason(tmp_path):
    write_pdf(tmp_path / "a.PDF", title="Alpha")
    (tmp_path / "bad.pdf").write_bytes(b"not a pdf")
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 nothing else")
    (tmp_path / "link.pdf").symlink_to(tmp_path / "a.PDF")
    (tmp_path / "folder.pdf").mkdir()
    write_pdf(tmp_path / ".hidden.pdf")
    (tmp_path / "notes.txt").write_text("x")

    results = {path.name: found for path, found in read_folder(tmp_path)}

    assert sorted(results) == ["a.PDF", "bad.pdf", "broken.pdf", "link.pdf"]
    assert results["a.PDF"].fields["title"] == "Alpha" and len(results["a.PDF"].sha256) == 64
    assert results["bad.pdf"] == "not a PDF"
    assert isinstance(results["broken.pdf"], str)
    assert results["link.pdf"] == "not a regular file"


def test_a_pdf_that_crashes_its_process_does_not_stop_the_others(tmp_path):
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        write_pdf(tmp_path / name, title=name[0] * 5)

    results = {path.name: found for path, found in read_folder(tmp_path, _crash_on_b)}

    assert results["b.pdf"] == "the PDF reader stopped on this file"
    assert [results[n].fields["title"] for n in ("a.pdf", "c.pdf")] == ["aaaaa", "ccccc"]


def test_an_unreadable_file_is_reported(tmp_path, monkeypatch):
    def fail(_path):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(extract, "read_pdf", fail)
    assert read_one(tmp_path / "a.pdf") == "cannot be read (Permission denied)"


def test_an_error_while_parsing_is_the_reason(tmp_path):
    write_pdf(tmp_path / "a.pdf")
    ((_, found),) = read_folder(tmp_path, _fail)
    assert found == "cannot be read (boom)"


def test_one_pdf_gives_its_fields_hash_or_reason(tmp_path):
    good = read_one(write_pdf(tmp_path / "a.pdf", title="Alpha"))
    (tmp_path / "bad.pdf").write_bytes(b"no")

    assert (good.fields["title"], good.title_source, len(good.sha256)) == ("Alpha", "metadata", 64)
    assert read_one(tmp_path / "bad.pdf") == "not a PDF"


def _hang_on_b(path):
    if path.name == "b.pdf":
        time.sleep(60)
    return read_one(path)


def test_a_pdf_that_takes_too_long_is_left_out_and_the_others_are_read(tmp_path, monkeypatch):
    monkeypatch.setattr(extract.os, "cpu_count", lambda: 1)  # one worker: it must be replaced
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        write_pdf(tmp_path / name, title=name[0] * 5)

    results = {path.name: found for path, found in read_folder(tmp_path, _hang_on_b, timeout=1)}

    assert results["b.pdf"] == "took longer than 1 s to read"
    assert [results[n].fields["title"] for n in ("a.pdf", "c.pdf")] == ["aaaaa", "ccccc"]


def test_the_time_limit_is_15_seconds_unless_set():
    assert extract.DEFAULT_TIMEOUT == 15


def test_a_worker_answers_each_path_until_its_pipe_closes(tmp_path):
    ours, theirs = Pipe()
    ours.send(write_pdf(tmp_path / "a.pdf", title="Alpha"))
    ours.send(tmp_path / "missing.pdf")
    thread = Thread(target=serve, args=(theirs, read_one))
    thread.start()

    assert ours.recv() is None  # ready
    assert ours.recv().fields["title"] == "Alpha"
    assert ours.recv().startswith("cannot be read")
    ours.close()
    thread.join()


def test_a_worker_turns_an_error_into_the_reason(tmp_path):
    ours, theirs = Pipe()
    ours.send(tmp_path / "a.pdf")
    thread = Thread(target=serve, args=(theirs, _fail))
    thread.start()
    ours.recv()

    assert ours.recv() == "cannot be read (boom)"
    ours.close()
    thread.join()
