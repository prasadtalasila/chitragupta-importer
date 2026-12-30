"""Compare what `pdfs` reads from a folder of PDFs with a bibliography of the same files.

Writes nothing and prints totals only, so it is safe to run on a private
library. Entries are paired with PDFs by the file name in their `file` field.
"""

import re
from collections import Counter
from pathlib import Path

import click

from chitragupta_importer.bibfile import file_parts, parse_bibtex
from chitragupta_importer.byline import author_names, fields_year, surname
from chitragupta_importer.latex import clean, decode, title_key
from chitragupta_importer.sources.pdf.extract import Found, read_folder

FIELDS = ("title", "author", "year", "doi", "journal", "volume", "number", "pages", "publisher")


def _comparable(name: str, fields: dict[str, str]):
    """The field in the form in which two sources should agree."""
    if name == "author":
        return tuple(sorted(map(surname, author_names(fields.get("author", "")))))
    if name == "year":
        return fields_year(fields)
    value = decode(clean(fields.get(name, ""))).lower()
    if name == "pages":
        return "-".join(re.findall(r"\w+", value))
    return value.strip() if name == "doi" else title_key(value)


def _pdf_names(value: str) -> list[str]:
    paths = (pieces[1] if len(pieces) == 3 else ":".join(pieces) for pieces in file_parts(value))
    return [Path(path).name for path in paths if path.lower().endswith(".pdf")]


def compare(drafted: dict[str, dict], reference: list[dict]) -> dict[str, Counter]:
    """Per field: how many are in the reference, drafted, comparable and equal."""
    counts = {name: Counter() for name in FIELDS}
    for entry in reference:
        ours = next((drafted[n] for n in _pdf_names(entry.get("file", "")) if n in drafted), None)
        if ours is None:
            continue
        for name in FIELDS:
            mine, theirs = _comparable(name, ours), _comparable(name, entry)
            counts[name].update(reference=bool(theirs), drafted=bool(mine))
            counts[name].update(compared=bool(mine and theirs), equal=bool(mine) and mine == theirs)
    return counts


@click.command()
@click.argument("pdf_dir", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.argument("bibliography", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def main(**paths: Path) -> None:
    """Print how well PDF_DIR's metadata matches BIBLIOGRAPHY."""
    results = read_folder(paths["pdf_dir"])
    drafted = {path.name: found.fields for path, found in results if isinstance(found, Found)}
    reference = parse_bibtex(paths["bibliography"].read_text(encoding="utf-8-sig")).entries
    click.echo(f"PDFs {len(results)}, read {len(drafted)}, reference entries {len(reference)}")
    click.echo("field reference drafted compared equal")
    for name, count in compare(drafted, reference).items():
        click.echo(
            f"{name} {count['reference']} {count['drafted']} {count['compared']} {count['equal']}"
        )


if __name__ == "__main__":
    main()
