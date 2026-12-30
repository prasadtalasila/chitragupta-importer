"""A process that reads PDFs one at a time, and is replaced if one stops or stalls it."""

from collections.abc import Callable
from multiprocessing import get_context
from multiprocessing.connection import Connection
from pathlib import Path

_CRASHED = "the PDF reader stopped on this file"
# Workers are started from several threads, where forking is not safe.
_SPAWN = get_context("spawn")


def serve(conn: Connection, reader: Callable[[Path], object]) -> None:
    """The process's loop: answer each path with `reader`'s result or why it failed."""
    conn.send(None)  # ready
    while True:
        try:
            path = conn.recv()
        except EOFError:
            return
        try:
            result = reader(path)
        except Exception as error:  # noqa: BLE001  # pylint: disable=broad-exception-caught
            result = f"cannot be read ({error})"
        conn.send(result)


class Worker:
    """One reading process, started when first needed."""

    def __init__(self, reader: Callable[[Path], object]) -> None:
        self._reader = reader
        self._process = None
        self._conn = None

    def _start(self) -> None:
        self._conn, child = _SPAWN.Pipe()
        self._process = _SPAWN.Process(target=serve, args=(child, self._reader), daemon=True)
        self._process.start()
        child.close()
        self._conn.recv()  # so that starting up does not count against the first PDF

    def read(self, path: Path, timeout: float) -> object:
        """`reader`'s result for `path`, or why there is none within `timeout` seconds."""
        try:
            if self._process is None:
                self._start()
            self._conn.send(path)
            if self._conn.poll(timeout):
                return self._conn.recv()
            reason = f"took longer than {timeout:g} s to read"
        except (EOFError, OSError):
            reason = _CRASHED
        self.close()
        return reason

    def close(self) -> None:
        """Kill the process, if there is one."""
        if self._process is not None:
            self._process.kill()
            self._process.join()
            self._conn.close()
            self._process = None
