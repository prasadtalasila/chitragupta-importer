"""OpenAlex work records, read from the JSON of the works API."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from chitragupta_importer.normalise import normal_doi

SELECT = (
    "id,doi,title,publication_year,primary_location,authorships,"
    "cited_by_count,fwci,counts_by_year,is_retracted,type,primary_topic,"
    "open_access,referenced_works"
)


def short_id(url_or_id: str) -> str:
    """The OpenAlex ID without its URL prefix: `.../W12` gives `W12`."""
    return url_or_id.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Work:  # pylint: disable=too-many-instance-attributes
    """One OpenAlex work; absent values are "", None or empty tuples."""

    id: str
    doi: str
    title: str
    year: int | None
    venue: str
    authors: tuple[str, ...]
    cited_by_count: int | None
    fwci: float | None
    counts_by_year: tuple[tuple[int, int], ...]
    retracted: bool | None
    work_type: str
    subfield: str
    oa_url: str
    referenced_works: tuple[str, ...]


def _path(data: Mapping[str, Any], *keys: str) -> Any:
    """The value at the nested keys, or None when any parent is null or missing."""
    for key in keys:
        if not isinstance(data, Mapping):
            return None
        data = data.get(key)
    return data


def work_from_json(data: Mapping[str, Any]) -> Work:
    """Build a `Work` from OpenAlex JSON, tolerating null and missing fields."""
    return Work(
        id=short_id(data["id"]),
        doi=normal_doi(data.get("doi") or ""),
        title=data.get("title") or "",
        year=data.get("publication_year"),
        venue=_path(data, "primary_location", "source", "display_name") or "",
        authors=tuple(
            _path(a, "author", "display_name") or "" for a in data.get("authorships") or ()
        ),
        cited_by_count=data.get("cited_by_count"),
        fwci=data.get("fwci"),
        counts_by_year=tuple(
            (c["year"], c["cited_by_count"]) for c in data.get("counts_by_year") or ()
        ),
        retracted=data.get("is_retracted"),
        work_type=data.get("type") or "",
        subfield=_path(data, "primary_topic", "subfield", "display_name") or "",
        oa_url=_path(data, "open_access", "oa_url") or "",
        referenced_works=tuple(short_id(u) for u in data.get("referenced_works") or ()),
    )
