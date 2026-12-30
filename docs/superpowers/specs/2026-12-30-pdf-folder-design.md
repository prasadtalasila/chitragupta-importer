# Importing a folder of PDFs

`chitragupta-importer pdfs --pdf-dir DIR --out PAPERS [--timeout SECONDS] [--dry-run]` adds an entry
for each PDF of `DIR` to the papers directory, without any network. The reasons
are in ADR-0016.

## Input

Each visible `*.pdf` directly in `DIR`. A symbolic link, a file over 100 MiB and
a file that is not a PDF are left out with a reason. `DIR` and `PAPERS` may not
overlap. A PDF not read within `--timeout` seconds, 15 by default, is left out
too, so that a pathological file cannot stall the run. A PDF that needs a password is named after its file.

## Fields

| Field | Taken from, first found |
| :--- | :--- |
| title | XMP `dc:title`; basic title; largest text of page 1; file name |
| author | XMP `dc:creator`; basic author |
| year | XMP `prism:coverDate` or `publicationDate`; creation date |
| doi | XMP `doi`; page 1 |
| journal, volume, number, pages | XMP `prism` |
| publisher | XMP `dc:publisher` |

Junk titles and authors (`Microsoft Word - x.doc`, `admin`) are passed over.
XMP with a DTD or over 1,000,000 characters is ignored. An entry with a DOI or
journal is `article`, any other `misc`.

## Adding

PDFs are taken in file name order. One is skipped when an entry, existing or
added by this run, has in this order: the same PDF hash (of `files/<citekey>.pdf`
or a file in `files/` that its `file` field names), the same DOI or arXiv ID,
the same title, authors and year, or the same title.

An entry without a lock line whose `local` record in `pdfs.lock` matches its PDF
gets one, so that a run stopped between the two writes is repaired by a rerun.

The citekey follows the key rule, with a suffix if the key, or the name of a
stray PDF in `files/`, is taken. The lock line is `bib:<citekey>`, so `zotero`
treats the entry as one from `bib`: it takes it over only when the titles match
too. The PDF is copied to
`files/<citekey>.pdf` and recorded in `pdfs.lock` as `local`.

Existing entries keep their text. A run with nothing to add, and a dry run,
write nothing.
