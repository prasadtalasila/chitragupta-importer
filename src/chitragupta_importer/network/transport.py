"""The HTTP seam of the OpenAlex client: one GET, and its response."""

import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass

TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Response:
    """An HTTP response: status, headers and body."""

    status: int
    headers: Mapping[str, str]
    body: bytes


Transport = Callable[[str], Response]


def urllib_transport(url: str) -> Response:
    """GET `url`. An HTTP error status becomes a Response; network errors propagate."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as reply:  # pragma: no cover
            return Response(reply.status, dict(reply.headers), reply.read())
    except urllib.error.HTTPError as error:
        return Response(error.code, dict(error.headers), error.read())
