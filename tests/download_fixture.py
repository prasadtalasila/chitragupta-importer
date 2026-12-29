"""A fake opener for the PDF downloader: scripted replies, and every call recorded."""

import io
from collections.abc import Mapping

from network_fixture import FakeClock

from chitragupta_importer.sources.bib.download import Downloader, Reply

PDF = b"%PDF-1.7 body"


class FakeBody(io.BytesIO):
    """A body that remembers being closed, and may fail or take time while it is read."""

    def __init__(self, data=b"", *, error=None, on_read=None):
        super().__init__(data)
        self._error, self._on_read = error, on_read

    def read(self, amount=-1, /):
        if self._error is not None:
            raise self._error
        if self._on_read is not None:
            self._on_read()
        return super().read(amount)


def reply(data=PDF, status=200, body=None, **headers):
    """A Reply; `retry_after="5"` gives the header `retry-after`."""
    named = {name.replace("_", "-"): value for name, value in headers.items()}
    return Reply(status, named, body or FakeBody(data))


def is_closed(answer):
    """Whether the reply's body was closed."""
    return getattr(answer.body, "closed")


class FakeOpener:
    """Answers each URL from the first scripted key it contains; a list is consumed in order."""

    def __init__(self, script: Mapping[str, object]):
        self._script = dict(script)
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        for key, scripted in self._script.items():
            if key in url:
                step = scripted.pop(0) if isinstance(scripted, list) else scripted
                if isinstance(step, Exception):
                    raise step
                return step() if callable(step) else step
        raise AssertionError(f"unscripted URL: {url}")

    @property
    def urls(self):
        """The URLs asked for, in order."""
        return [url for url, _ in self.calls]


def downloader(script, clock=None):
    """A Downloader over a FakeOpener; returns both."""
    opener = FakeOpener(script)
    return Downloader(opener, clock or FakeClock()), opener
