# chitragupta-importer

[![PyPI](https://img.shields.io/pypi/v/chitragupta-importer)](https://pypi.org/project/chitragupta-importer/)

Import papers from Zotero, a BibTeX file or a folder of PDFs for
[chitragupta](https://github.com/prasadtalasila/chitragupta).

chitragupta-importer writes a `papers/` directory with one bibliography and one
PDF per paper. It keeps each paper's citekey from run to run, finds missing
details and PDFs through OpenAlex and arXiv, and builds a citation network. It
never changes your Zotero data, your `.bib` file or your original PDFs, and
writes nothing outside the directory you give with `--out`.

## Installation

With [uv](https://docs.astral.sh/uv/) installed (Python 3.12 or later):

```bash
uv tool install chitragupta-importer          # zotero, bib and network
uv tool install 'chitragupta-importer[pdf]'   # also pdfs
```

The `pdf` extra adds [PyMuPDF](https://pymupdf.readthedocs.io), which is under
the [AGPL-3.0 or a commercial licence](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright),
unlike this MIT project.

For development, see the
[developer guide](https://github.com/prasadtalasila/chitragupta-importer/blob/main/DEVELOPER.md).

## Quick Start

See what an import of your Zotero library would do, then run it:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers --dry-run
chitragupta-importer zotero --data-dir ~/Zotero --out papers
```

> [!TIP]
> Every import command takes `--dry-run`, which prints the summary and writes
> nothing. Every command takes `--help`.

## Commands

`zotero`, `bib` and `pdfs` can update the same `papers/`, in any order. A run
that cannot go ahead prints the problem and exits with status 1.

### zotero - Import your Zotero library

```bash
chitragupta-importer zotero --data-dir DIR --out PAPERS
    [--bootstrap FILE] [--merge-duplicates] [--dry-run]
```

Zotero shows its data directory, which holds `zotero.sqlite` and `storage/`,
under Settings > Advanced > Files and Folders. Only items with a PDF are
imported; the summary counts the rest by reason.

If your drafts cite papers from an older bibliography, pass it with
`--bootstrap` in the first run to keep its citekeys. Later runs find them in
`papers/`:

```bash
# first run
chitragupta-importer zotero --data-dir ~/Zotero --out papers \
    --bootstrap old.bib --merge-duplicates
# later runs
chitragupta-importer zotero --data-dir ~/Zotero --out papers --merge-duplicates
```

`--bootstrap` takes only the citekeys; all other fields come from Zotero,
without notes or annotations. The summary counts the old entries that got no
entry of their own:

- **unmatched:** no item has the same PDF, DOI, URL or title.
- **not included:** the item has no PDF. Its citekey is reserved until it has one.
- **dropped:** another entry for the same item kept its citekey. The dropped
  citekey is never used again.

**Duplicates** are items with the same type and title, ignoring case and
punctuation, that share a DOI, a URL or an identical PDF. In a bootstrap run,
items also count when the URL of one old entry matches them all and its title
cannot tell them apart. A run that finds duplicates lists them and stops, unless
you pass `--merge-duplicates`. Merging keeps the item with a PDF, or the oldest
if several or none have one. That item gains the others' collections and tags,
and their attachments if it has no PDF of its own. Groups found only through an
old entry's URL are saved in `merges.lock`, so that later runs merge them too.
To import those items separately, delete their line or the whole file.

### bib - Import a BibTeX file

```bash
chitragupta-importer bib --bib FILE --out PAPERS [--pdf-dir DIR] [--dry-run]
```

Each entry is looked up in OpenAlex and its PDF downloaded from OpenAlex, or
from arXiv if OpenAlex has no copy, and from no other site. Entries without a
PDF are left out, and the summary says why. In a trial with 33 computer science
entries, 16 had a PDF at one of the two. Needs `OPENALEX_API_KEY`.

> [!NOTE]
> **Cost and time:** a PDF from OpenAlex costs $0.01 and a title search $0.001,
> out of a free $1 a day; arXiv is free. The run prints the cost before it
> downloads, and waits 10 seconds between downloads, so 50 PDFs take over 8
> minutes. If it stops or the allowance runs out, run the same command later.
> PDFs already in `papers/` are not downloaded again.

**Your own PDFs.** Put them in one folder, name each in the `file` field of its
entry, and pass the folder with `--pdf-dir`:

```bibtex
@phdthesis{smith2020,
  title = {Tides},
  author = {Smith, Jo},
  year = {2020},
  file = {smith-tides.pdf},
}
```

```bash
chitragupta-importer bib --bib refs.bib --pdf-dir pdfs --out papers
```

Your PDF is used before any download, and keeps the entry even when OpenAlex
does not know the paper, which helps with theses and reports.

A `.bib` file from someone else could point at any file on your computer, so
the `file` field may only name a file directly inside the folder:

- These forms work: `smith.pdf`, `:smith.pdf:PDF` and
  `Full Text:smith.pdf:application/pdf`. Of several files, the first `.pdf` is
  used.
- Paths, symbolic links and hidden files are refused, and so are names with any
  of these characters: ``/ \ : $ % ~ * ? [ ] { } ` ! < > | "``
- The file must be a PDF of at most 100 MiB.
- The folder cannot contain the `--out` directory or be inside it.

A refused PDF is listed with the reason, and OpenAlex and arXiv are tried
instead. Without `--pdf-dir`, the `file` field is ignored. Keep only papers in
the folder, since an entry can still name the wrong one; the summary lists each
PDF used. A Zotero export has paths such as `files/12/smith.pdf`: move those
PDFs into one folder and cut the paths to file names, or use `zotero`.
[`bib-files/`](https://github.com/prasadtalasila/chitragupta-importer/tree/main/bib-files)
has a small example with files that work and files that are refused:

```bash
chitragupta-importer bib --bib bib-files/refs.bib \
    --pdf-dir bib-files/source-pdfs --out papers --dry-run
```

**What ends up in an entry.** Your own values are kept. OpenAlex fills in
missing fields and adds `doi`, `oa_url` and `pdf_url`. Only common BibTeX
fields are copied. A field that is too long is dropped, and one with LaTeX
commands other than accents and simple formatting is written as plain text. A
citekey with characters such as `:` or `/` is replaced; chitragupta cannot
update drafts for these, so change them by hand. The summary lists all of these.

Of several versions of a paper in OpenAlex, one with a PDF is picked, preferring
a published version to a preprint, then the latest; the summary names it. If it
is not the version you cite (another year, or a report instead of an article),
its volume, number, pages, publisher and journal are not filled in.

### pdfs - Add a folder of PDFs

```bash
chitragupta-importer pdfs --pdf-dir DIR --out PAPERS [--timeout SECONDS] [--dry-run]
```

For PDFs that have no `.bib` file. It asks no network and needs no API key.
Fields come from the PDF's XMP metadata, then its basic metadata, then page 1
(for a title or DOI), so entries can be incomplete or wrong. In a trial with 710
PDFs compared with their Zotero entries, where both had a value, 98% of the
DOIs, 81% of the author lists and 80% of the titles agreed. Only half the
entries with authors got the right list, and the year is often that of the
file's creation. The summary lists the titles taken from page 1 or the file
name. Correct entries in `papers/bibliography.bib`; later runs keep your changes.

Only PDFs directly inside the folder are read, up to 100 MiB each, without
symbolic links or hidden files. A PDF that takes more than 15 seconds to read is
left out and listed, so that one bad file cannot stall the run; change the limit
with `--timeout`.

`pdfs` only adds. It skips a PDF that has, in this order:

- the same file as an entry's PDF;
- the same DOI or arXiv ID;
- the same title, authors and year;
- the same title.

The same checks apply between two PDFs of one folder. The last rule also skips a
different document with the same title, such as a second "Invoice", and the
summary lists it. An entry you delete is added again, under a new citekey, while
its PDF stays in the folder.

### network - Build a citation network

```bash
chitragupta-importer network --out PAPERS
    [--max-cited N] [--max-citing N] [--max-newest-citing N]
    [--max-citing-per-paper N] [--min-links N]
    [--request-interval SECONDS] [--refresh] [--mailto ADDRESS]
```

Writes `citation-network.gexf`, which chitragupta reads: your papers, the papers
they cite and the papers that cite them. Needs `OPENALEX_API_KEY`. These options
keep the network small:

- `--max-cited` (50): most outside papers that your papers cite.
- `--max-citing` (50): most outside papers that cite yours, keeping those with
  the most links to yours, chosen from the most cited.
- `--max-newest-citing` (20): the newest papers that cite yours, kept as well,
  so that recent work appears before it is widely cited. Treat these as leads.
  `0` turns them off and saves the extra requests.
- `--max-citing-per-paper` (50): citing papers fetched for each of your papers,
  the most cited, then the newest.
- `--min-links` (3): fewest links to your papers that an outside paper needs.

For 600 papers, a first build costs about $0.10 to $0.20 of the daily $1, plus
$1 for every 1,000 title searches. Requests are at least a second apart.
Responses are cached: works for 180 days, searches and lists of citing papers
for 30, works that OpenAlex did not have for 7. `--refresh` ignores the cache.
`--mailto` sends OpenAlex a contact address. A failed run leaves only the cache.

The summary lists papers not found in OpenAlex. Add the DOI in Zotero and import
again, or add a line `<citekey><TAB><work ID>` to `openalex.lock`, with a work ID
such as `W2741809807`; that paper is not searched for again.

## Using Commands Together

Two records are the same paper when their titles agree and they share a DOI, an
arXiv ID or a PDF, or have the same authors and year.

- If Zotero and the `.bib` file both have a paper, Zotero wins: `bib` skips it,
  and `zotero` takes over an entry that `bib` added earlier, with its citekey.
- `zotero` takes over an entry that `pdfs` added on the same terms. Titles from
  PDFs often differ, which can leave two entries for one paper.
- `bib` updates an entry that `pdfs` added only if the titles match and they
  share a DOI, an arXiv ID or a PDF from `--pdf-dir`.
- `bib` never removes an entry. To remove one, delete it from
  `papers/bibliography.bib`.

## Output

```text
papers/
├── bibliography.bib       one entry per paper
├── files/<citekey>.pdf    the PDF of each paper
├── citekeys.lock          the citekey of each paper
├── collections.lock       the short name of each Zotero collection
├── renames.lock           old citekeys and their replacements
├── merges.lock            duplicates found only through an old entry's URL
├── pdfs.lock              source and SHA-256 of each PDF from `bib` or `pdfs`
├── citation-network.gexf  the citation network
├── openalex.lock          the OpenAlex work ID of each paper
└── .openalex-cache/       saved OpenAlex responses
```

Files appear when there is something to put in them. Keep the lock files: later
runs need them to give each paper the same citekey. A run is refused if
`renames.lock` is there without `citekeys.lock`. Each entry from Zotero lists
its collections in the `cg-collections` field, and a comment at the top of the
bibliography names each collection.

**Citekeys.** A new citekey is the first creator's last name, the first word of
the title and the year, shortened to at most 20 characters:
`ostrander_calibrating_2024` becomes `ostrander_calib_2024`. If it is taken, the
next paper gets `-1`, then `-2`. Once given, a citekey never moves to another
paper. Dropped citekeys, those of merged items, and old ones longer than 30
characters are replaced; the change is recorded in `renames.lock` and the
bibliography, and chitragupta uses it to update your drafts. A PDF under an old
name stays in `files/` and is reported as unreferenced. If you bootstrapped with
a version before 0.3.0, which recorded no renames for dropped citekeys,
bootstrap again into an empty directory.

## Configuration

`bib` and `network` need a free [OpenAlex](https://openalex.org) API key
([get one](https://openalex.org/settings/api)) in the environment. Never commit
it.

```bash
export OPENALEX_API_KEY=...
```

## Redistribution and licensing

- Each PDF keeps its own copyright. Finding it at OpenAlex or arXiv does not
  give you the right to share it.
- The title inside a PDF from OpenAlex is not checked.
- A downloaded PDF may be a preprint, with different text and page numbers from
  the version you cite.

## More Information

- [Design documents](https://github.com/prasadtalasila/chitragupta-importer/tree/main/docs/superpowers/specs)
  and [decisions](https://github.com/prasadtalasila/chitragupta-importer/tree/main/docs/adr)
- [Glossary](https://github.com/prasadtalasila/chitragupta-importer/blob/main/GLOSSARY.md)

## License

[MIT](https://github.com/prasadtalasila/chitragupta-importer/blob/main/LICENSE)
