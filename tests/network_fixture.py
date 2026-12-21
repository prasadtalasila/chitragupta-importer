"""Builders of OpenAlex JSON for the network tests."""

from typing import Any


def work_json(id: str, **overrides: Any) -> dict[str, Any]:  # pylint: disable=redefined-builtin
    """A full OpenAlex work with sensible defaults; `overrides` replace fields."""
    work: dict[str, Any] = {
        "id": f"https://openalex.org/{id}",
        "doi": f"https://doi.org/10.1/{id.lower()}",
        "title": "A title",
        "publication_year": 2020,
        "primary_location": {"source": {"display_name": "A Journal"}},
        "authorships": [
            {"author": {"display_name": "Ada"}},
            {"author": {"display_name": "Bob"}},
        ],
        "cited_by_count": 7,
        "fwci": 1.5,
        "counts_by_year": [
            {"year": 2021, "cited_by_count": 3},
            {"year": 2020, "cited_by_count": 4},
        ],
        "is_retracted": False,
        "type": "article",
        "primary_topic": {"subfield": {"display_name": "A Subfield"}},
        "open_access": {"oa_url": "https://example.org/a.pdf"},
        "referenced_works": [],
    }
    work.update(overrides)
    return work
