# chitragupta-importer

[![PyPI](https://img.shields.io/pypi/v/chitragupta-importer)](https://pypi.org/project/chitragupta-importer/)

Import papers from Zotero, a BibTeX file or a folder of PDFs for
[chitragupta](https://github.com/prasadtalasila/chitragupta).

Writes a `papers/` directory with one bibliography and one PDF per paper, keeps
each paper's citekey from run to run, fills in missing details and PDFs from
OpenAlex and arXiv, and builds a citation network. Your Zotero data, `.bib` file
and original PDFs are only read.

## Installation

Needs Python 3.12 or later. With [uv](https://docs.astral.sh/uv/):

```bash
uv tool install chitragupta-importer          # zotero, bib and network
uv tool install 'chitragupta-importer[pdf]'   # the same, and pdfs
```

The `pdf` extra adds [PyMuPDF](https://pymupdf.readthedocs.io), which is under
the [AGPL-3.0 or a commercial licence](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright),
unlike this MIT project.

For development, see the
[developer guide](https://github.com/prasadtalasila/chitragupta-importer/blob/main/DEVELOPER.md),
[design documents](https://github.com/prasadtalasila/chitragupta-importer/tree/main/docs/superpowers/specs),
[decisions](https://github.com/prasadtalasila/chitragupta-importer/tree/main/docs/adr) and
[glossary](https://github.com/prasadtalasila/chitragupta-importer/blob/main/GLOSSARY.md).

## Quick Start

`bib` and `network` need a free [OpenAlex API key](https://openalex.org/settings/api):

```bash
export OPENALEX_API_KEY=your_key
```

Import from one or more sources, then build the network:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers
chitragupta-importer bib --bib refs.bib --out papers
chitragupta-importer pdfs --pdf-dir pdfs --out papers   # needs the pdf extra
chitragupta-importer network --out papers
```

> **Try it first:** `zotero`, `bib` and `pdfs` take `--dry-run`, which prints the
> summary and writes nothing. Every command takes `--help`.

## Commands

### zotero - Import your Zotero library

```bash
chitragupta-importer zotero --data-dir DIR --out DIR
    [--bootstrap FILE] [--merge-duplicates] [--dry-run]
```

`--data-dir` holds `zotero.sqlite` and `storage/`; Zotero shows it under
Settings > Advanced > Files and Folders. Only your personal library is read, not
group libraries, and only items with a PDF are imported.

**Keep old citekeys.** If your drafts cite an older bibliography, pass it in the
first run only. Its citekeys are kept; all other fields come from Zotero.

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers \
    --bootstrap old.bib --merge-duplicates
```

The summary counts old entries that are *unmatched* (no item has the same PDF,
DOI, URL or title), *not included* (the item has no PDF; its citekey is reserved)
or *dropped* (another entry for the same item kept its citekey).

**Duplicates** are items with the same type and title that share a DOI, a URL or
an identical PDF. A run that finds any lists them and stops, unless you pass
`--merge-duplicates`. Merging keeps the oldest item with a PDF and gives it the
collections and tags of the others. Your Zotero library does not change.

In a bootstrap run, items also count as duplicates when one old entry's URL
matches them all and its title cannot tell them apart. These groups are saved in
`merges.lock`; delete a line there to import its items separately.

### bib - Import a BibTeX file

```bash
chitragupta-importer bib --bib FILE --out DIR [--pdf-dir DIR] [--dry-run]
```

Looks each entry up in OpenAlex and downloads its PDF from OpenAlex, or else from
arXiv, and from no other site. Entries without a PDF are left out and listed with
the reason. In a trial with 33 computer science entries, 16 had a PDF there.

> **Cost and time:** a PDF from OpenAlex costs $0.01 and a title search $0.001,
> out of a free $1 a day; arXiv is free. `--dry-run` downloads nothing but still
> pays for searches. Downloads are 10 seconds apart, so 50 PDFs take over 8
> minutes. To resume a run that stopped, run it again: PDFs it has are kept.

**Your own PDFs** are used before any download, and also for papers that OpenAlex
does not know, such as theses. Put them in one folder, name each in its entry, as
in `file = {smith-tides.pdf}`, and pass the folder:

```bash
chitragupta-importer bib --bib refs.bib --pdf-dir pdfs --out papers
```

> **Untrusted `.bib` files:** a file from someone else could name any file on your
> computer, so `file` may only name a PDF directly inside the folder. Keep only
> papers there, and check the PDFs that the summary lists: an entry can still name
> the wrong one.

- Accepted: `smith.pdf`, `:smith.pdf:PDF` and
  `Full Text:smith.pdf:application/pdf`. Of several files, the first PDF counts.
- Refused: paths, symbolic links, hidden files, files over 100 MiB, and names
  with any of ``/ \ : $ % ~ * ? [ ] { } ` ! < > | "``. The summary gives the
  reason, and OpenAlex and arXiv are tried instead.
- The folder and the `--out` directory cannot contain each other.
- A Zotero export has paths such as `files/12/smith.pdf`. Move the PDFs into one
  folder and cut the paths to file names, or use `zotero`.

[`bib-files/`](https://github.com/prasadtalasila/chitragupta-importer/tree/main/bib-files)
has a small example of accepted and refused files.

**Entry fields.** Your values are kept and OpenAlex fills the gaps. The summary
lists what to check:

- fields dropped because they are too long, or written as plain text because of
  unsafe LaTeX;
- citekeys replaced because of characters such as `:` or `/`, which you must
  change in your drafts by hand;
- the version used when OpenAlex has several. If it is not the one you cite, its
  volume, number, pages, publisher and journal are not filled in.

### pdfs - Add a folder of PDFs

```bash
chitragupta-importer pdfs --pdf-dir DIR --out DIR [--timeout SECONDS] [--dry-run]
```

For PDFs without a `.bib` file. Needs the `pdf` extra, but no network or API key.
Reads each PDF directly inside the folder, up to 100 MiB, except symbolic links
and hidden files. A PDF that takes longer than `--timeout` (15 seconds) to read
is left out and listed, so that one bad file cannot stall the run.

> **Check the entries:** details come from the PDF's metadata and first page, and
> can be missing or wrong. In a trial with 710 PDFs, where both had a value, 98%
> of the DOIs, 81% of the author lists and 80% of the titles agreed with Zotero.
> Only half the entries with authors got the right list, and the year is often
> that of the file. Correct them in `papers/bibliography.bib`; later runs keep
> your changes.

`pdfs` only adds. It skips a PDF that has the same file, DOI, arXiv ID or title
as an entry or an earlier PDF. This can skip a different document with the same
title, such as a second "Invoice", so check the skipped files in the summary. An
entry you delete comes back, with a new citekey, while its PDF is in the folder.

### network - Build a citation network

```bash
chitragupta-importer network --out DIR [--max-cited N] [--max-citing N]
    [--max-newest-citing N] [--max-citing-per-paper N] [--min-links N]
    [--request-interval SECONDS] [--refresh] [--mailto ADDRESS]
```

Writes `citation-network.gexf`, which chitragupta reads: your papers, the papers
they cite and the papers that cite them.

| Option | Default | Meaning |
| :--- | ---: | :--- |
| `--max-cited` | 50 | Most outside papers cited by yours |
| `--max-citing` | 50 | Most outside papers citing yours |
| `--max-newest-citing` | 20 | Newest papers citing yours, kept as well; `0` for none |
| `--max-citing-per-paper` | 50 | Citing papers fetched for each of your papers |
| `--min-links` | 3 | Fewest links to your papers that an outside paper needs |
| `--request-interval` | 1 | Seconds between requests; at least 1 |
| `--refresh` | off | Ignore saved responses and fetch again |
| `--mailto` | none | Contact address sent to OpenAlex |

> **Cost:** a first build for 600 papers costs about $0.10 to $0.20 of the free $1
> a day, plus $1 for every 1,000 title searches. Responses are saved for 7 to 180
> days, so later builds cost less.

The summary counts the papers not found in OpenAlex and names the first few. Add
the DOI in Zotero and import again, or add a line `<citekey><TAB><work ID>`, with
an ID such as `W2741809807`, to `openalex.lock`.

## Combining sources

`zotero`, `bib` and `pdfs` can update the same `papers/`, in any order. Two
records are the same paper when their titles agree and they share a DOI, an arXiv
ID or a PDF.

- **Zotero wins.** `bib` skips a paper that came from Zotero, and `zotero` takes
  over an entry that `bib` or `pdfs` added. For these, the same title, authors
  and year are enough.
- **Titles from PDFs often differ**, which can leave two entries for one paper.
- **`bib` never removes an entry.** Delete it from `papers/bibliography.bib`, and
  from your `.bib` file so that it does not come back.

## Output

```text
papers/
├── bibliography.bib       one entry per paper
├── files/<citekey>.pdf    the PDF of each paper
├── citekeys.lock          the citekey of each paper
├── collections.lock       the short name of each Zotero collection
├── renames.lock           old citekeys and their replacements
├── merges.lock            duplicates found only through an old entry's URL
├── pdfs.lock              source and SHA-256 of each PDF from bib or pdfs
├── citation-network.gexf  the citation network
├── openalex.lock          the OpenAlex work ID of each paper
└── .openalex-cache/       saved OpenAlex responses
```

> **Keep the lock files:** later runs need them to give each paper the same
> citekey. Nothing is written outside the `--out` directory.

**Citekeys** join the first creator's last name, the first word of the title and
the year, in at most 20 characters, such as `ostrander_calib_2024`. If one is
taken, the next paper gets `-1`, then `-2`. A citekey never moves to another
paper. Dropped and merged citekeys, and old ones over 30 characters, are replaced
and recorded in `renames.lock` and the bibliography, from which chitragupta
updates your drafts. If you bootstrapped with a version before 0.3.0, bootstrap
again into an empty directory to record the dropped ones.

**Collections** from Zotero are in each entry's `cg-collections` field; a comment
at the top of the bibliography gives their names.

## Configuration

The only setting is `OPENALEX_API_KEY`, read from the environment by `bib` and
`network`. Never commit it.

## Redistribution and licensing

- Each PDF keeps its own copyright. Finding it at OpenAlex or arXiv does not give
  you the right to share it.
- The title inside a PDF from OpenAlex is not checked.
- A downloaded PDF may be a preprint, with different text and page numbers from
  the version you cite.

## License

[MIT](https://github.com/prasadtalasila/chitragupta-importer/blob/main/LICENSE)
