"""OpenAlex work records, read from the JSON of the works API."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from chitragupta_importer.identity import arxiv_id
from chitragupta_importer.normalise import normal_doi

SELECT = (
    "id,doi,title,publication_year,primary_location,authorships,"
    "cited_by_count,fwci,counts_by_year,is_retracted,type,primary_topic,"
    "open_access,referenced_works"
)
# What the `bib` command selects; a different selection is a different cache entry.
BIB_SELECT = (
    "id,doi,title,publication_year,primary_location,authorships,is_retracted,type,"
    "open_access,ids,biblio,has_content,best_oa_location"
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
    # Only the `bib` command asks OpenAlex for what these need.
    raw_authors: tuple[str, ...] = ()
    arxiv: str = ""
    biblio: Mapping[str, str] = field(default_factory=dict)
    publisher: str = ""
    pdf_url: str = ""
    has_pdf: bool = False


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
        raw_authors=tuple(
            a.get("raw_author_name") or _path(a, "author", "display_name") or ""
            for a in data.get("authorships") or ()
        ),
        arxiv=arxiv_id(_path(data, "ids", "arxiv") or data.get("doi") or ""),
        biblio={k: str(v) for k, v in (data.get("biblio") or {}).items() if v},
        publisher=_path(data, "primary_location", "source", "host_organization_name") or "",
        pdf_url=_path(data, "best_oa_location", "pdf_url") or "",
        has_pdf=bool(_path(data, "has_content", "pdf")),
    )
