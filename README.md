# chitragupta-importer

Imports your papers from Zotero or a BibTeX file into a `papers/` directory
that [chitragupta](https://github.com/prasadtalasila/chitragupta) can read. The
directory holds one bibliography and one PDF per paper.

It has four commands:

| Command | Purpose |
| :--- | :--- |
| `zotero` | import your personal Zotero library |
| `bib` | import a `.bib` file, with your own PDFs or ones from OpenAlex and arXiv |
| `pdfs` | add a folder of PDFs, using only what the files say |
| `network` | build a citation network of the imported papers |

`zotero`, `bib` and `pdfs` can update the same `papers/`, in any order. None of the
commands changes your Zotero data, your `.bib` file or your original PDFs, and
nothing is written outside the directory you give with `--out`.

## Install

With [uv](https://docs.astral.sh/uv/) installed:

```bash
uv tool install chitragupta-importer
```

`bib` and `network` look papers up in [OpenAlex](https://openalex.org) and need
a free [API key](https://openalex.org/settings/api) in the environment. Never
commit it.

```bash
export OPENALEX_API_KEY=...
```

Run any command with `--help` to see its options.

## Import from Zotero

Zotero shows where its data directory is under Settings > Advanced > Files and
Folders. It contains `zotero.sqlite` and `storage/`.

If your drafts already cite papers from an older bibliography, such as a BibTeX
export from Zotero, pass it with `--bootstrap` in the first run to keep its
citekeys. Try the run with `--dry-run` first, which prints the summary and
writes nothing:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers \
    --bootstrap old.bib --merge-duplicates --dry-run
```

Run it again without `--dry-run` to import. Later runs find the citekeys in
`papers/` and do not need `--bootstrap`:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers --merge-duplicates
```

Only items with a PDF are imported. The summary counts the rest by reason. If a
run cannot go ahead, it prints the problem, writes nothing and exits with
status 1.

### Duplicates

Two items are duplicates when they have the same type and title, ignoring case
and punctuation, and share a DOI, a URL or an identical PDF. In a bootstrap run,
items also count as duplicates when the URL of one old entry matches them all
and its title cannot tell them apart.

A run that finds duplicates lists them and stops, unless you pass
`--merge-duplicates`. Merging keeps the item that has a PDF. If several have one,
or none does, it keeps the oldest. That item gains the collections and tags of the others, and their
attachments if it has no PDF of its own.

Groups found only through an old entry's URL are saved in `merges.lock`, so that
later runs merge them too. To import those items separately, delete their line
or the whole file.

### Citekeys

A new citekey is the first creator's last name, the first word of the title and
the year, shortened to at most 20 characters: `ostrander_calibrating_2024`
becomes `ostrander_calib_2024`. If it is taken, the next paper gets `-1`, then
`-2`. Once given, a citekey never moves to another paper.

`--bootstrap` takes only the citekeys from the old bibliography. All other
fields come from Zotero, without notes or annotations. The summary counts the
old entries that did not get an entry of their own:

- unmatched: no item has the same PDF, DOI, URL or title.
- not included: the item has no PDF. Its citekey is reserved until it has one.
- dropped: another entry for the same item kept its citekey. The dropped citekey
  is never used again.

Some citekeys are replaced: dropped ones, those of merged items, and old ones
longer than 30 characters, which are shortened once. The importer records each
change in `renames.lock` and in the bibliography, and chitragupta uses that to
update your drafts. The PDF under the old name stays in `files/` and is reported
as unreferenced.

If you bootstrapped `papers/` with a version before 0.3.0, it has no renames for
dropped citekeys. Bootstrap again into an empty directory to get them.

## Import a BibTeX file

```bash
chitragupta-importer bib --bib refs.bib --out papers --dry-run
chitragupta-importer bib --bib refs.bib --out papers
```

The importer looks up each entry in OpenAlex and downloads the PDF from
OpenAlex, or from arXiv if OpenAlex has no copy. It downloads from no other
site. Entries without a PDF are left out, and the summary gives the reason for
each. In a trial with 33 computer science entries, 16 had a PDF at one of the
two.

A PDF from OpenAlex costs $0.01 and a title search $0.001, out of a free
allowance of $1 a day. arXiv is free. The run prints the cost before it
downloads, and waits 10 seconds between downloads, so 50 PDFs take over
8 minutes. If the allowance runs out or the run stops, run the same command
later. PDFs already in `papers/` are not downloaded again.

### Use your own PDFs

Put the PDFs in one folder, name each one in the `file` field of its entry, and
pass the folder with `--pdf-dir`:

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

The importer uses your PDF before looking at OpenAlex or arXiv for one. It also
keeps the entry when OpenAlex does not know the paper, which helps with theses
and reports. You still need `OPENALEX_API_KEY`, because OpenAlex fills in
missing fields.

A `.bib` file from someone else could point at any file on your computer. The
`file` field may therefore only name a file directly inside the folder:

- These forms work: `smith.pdf`, `:smith.pdf:PDF` and
  `Full Text:smith.pdf:application/pdf`. If the field lists several files, the
  first `.pdf` is used.
- Paths, symbolic links and hidden files are refused, and so are names with any
  of these characters: ``/ \ : $ % ~ * ? [ ] { } ` ! < > | "``
- The file must be a PDF of at most 100 MiB.
- The folder cannot contain the `--out` directory or be inside it.

When a PDF is refused, the summary says why and the importer tries OpenAlex and
arXiv. Without `--pdf-dir`, the `file` field is ignored.

Keep only papers in the folder, since an entry can still name the wrong PDF in
it. The summary lists each PDF it uses so that you can check.

BibTeX files exported by Zotero have paths such as `files/12/smith.pdf`. Move
those PDFs into one folder and cut the paths down to file names, or use the
`zotero` command.

[`bib-files/`](https://github.com/prasadtalasila/chitragupta-importer/tree/main/bib-files)
has a small example with files that work and files that are refused:

```bash
chitragupta-importer bib --bib bib-files/refs.bib \
    --pdf-dir bib-files/source-pdfs --out papers --dry-run
```

### What ends up in an entry

Your own values are kept. OpenAlex fills in missing fields and adds `doi`,
`oa_url` and `pdf_url`. Only common BibTeX fields are copied. A field that is
too long is dropped. A field with LaTeX commands other than accents and simple
formatting is written as plain text. The summary lists both.

A citekey with characters such as `:` or `/` is replaced. chitragupta cannot
update drafts for these, so the summary lists them for you to change by hand.

If OpenAlex lists several versions of a paper, such as a conference paper and a
journal article, the importer picks one with a PDF. Among those it prefers a
published version to a preprint, and then the latest. The summary names the
version.

If that is not the version you cite (another year, or a report instead of an
article), its volume, number, pages, publisher and journal are not filled in,
and the summary says so.

### Use it together with Zotero

Two records are the same paper when their titles agree and they share a DOI, an
arXiv ID or a PDF, or have the same authors and year. If Zotero and the `.bib`
file both have a paper, Zotero's version is used: `bib` skips it, and `zotero`
takes over an entry that `bib` added earlier, along with its citekey. If the
citekey of a new entry belongs to another paper, the new entry gets `-1`.

`bib` never removes an entry. To remove one, delete it from
`papers/bibliography.bib`.

### Before you rely on a PDF

- Each PDF keeps its own copyright. Finding it at OpenAlex or arXiv does not
  give you the right to share it.
- The importer does not check the title inside a PDF from OpenAlex.
- The PDF may be a preprint, with different text and page numbers from the
  version you cite.

## Import a folder of PDFs

Use `pdfs` for PDFs that have no `.bib` file. It asks no network and needs no
API key. It reads each PDF with [PyMuPDF](https://pymupdf.readthedocs.io), which
is an optional extra under the
[AGPL-3.0 or a commercial licence](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright),
unlike this MIT project:

```bash
uv tool install 'chitragupta-importer[pdf]'
chitragupta-importer pdfs --pdf-dir my-pdfs --out papers --dry-run
chitragupta-importer pdfs --pdf-dir my-pdfs --out papers
```

The fields come from the PDF's XMP metadata, then its basic metadata, then page
1 (for a title or DOI). Nothing is looked up, so entries can be incomplete or
wrong. In a trial with 710 PDFs compared with their Zotero entries, where both
had a value, 98% of the DOIs, 81% of the author lists and 80% of the titles
agreed. Fields are often missing: only half the entries with authors got the
right list. The year is often that of the file's creation. The summary lists the
titles taken from page 1 or the file name. Correct entries in
`papers/bibliography.bib`; later runs keep your changes.

A PDF that takes more than 15 seconds to read is left out and listed in the
summary, so that one bad file cannot stall the run. Change the limit with
`--timeout`, for example `--timeout 60` on a slow disk.

`pdfs` only adds. It never changes or removes an entry, and skips a PDF that
has, in this order:

- the same file as an entry's PDF;
- the same DOI or arXiv ID;
- the same title, authors and year;
- the same title.

The same checks apply between two PDFs of one folder. The last rule also skips a
different document with the same title, such as a second "Invoice": the summary
lists it. An entry you delete is added again while its PDF stays in the folder,
under a new citekey. Only PDFs directly inside the folder are read, up to
100 MiB each, without symbolic links or hidden files.

Later runs of the other commands can leave you with two entries for one paper,
since the titles that PDFs give often differ:

- `zotero` takes over an entry that `pdfs` added only if the titles match, and
  the two also share a DOI, an arXiv ID or a PDF, or have the same authors and
  year.
- `bib` updates such an entry only if the titles match and they share a DOI, an
  arXiv ID or a PDF from `--pdf-dir`.

## Build a citation network

After an import, run:

```bash
chitragupta-importer network --out papers
```

This writes `citation-network.gexf`, which chitragupta reads. The network
contains your papers, the papers they cite and the papers that cite them.
These options keep it small:

| Option | Default | Limit |
| :--- | :--- | :--- |
| `--max-cited` | 50 | outside papers that your papers cite |
| `--max-citing` | 50 | outside papers that cite yours |
| `--max-newest-citing` | 20 | newest papers that cite yours, kept as well |
| `--max-citing-per-paper` | 50 | citing papers fetched for each of your papers: the most cited, then the newest |
| `--min-links` | 3 | fewest links to your papers that an outside paper needs |

`--max-citing` keeps the papers with the most links to yours, chosen from the
most cited. `--max-newest-citing` adds more, ranked by year and then by
citations, so that a recent paper can appear before it is widely cited. Many
have few citations or none yet, so treat them as leads. `0` turns them off and
saves the extra requests. A paper of yours with fewer than 50 citing papers adds
none, since they are all among its most cited.

For 600 papers, a first build costs about $0.10 to $0.20 of the daily $1, plus
$1 for every 1,000 title searches. Looking up a single work is free, and lists
cost $0.10 per 1,000 requests. The summary shows the number of requests and the
estimated cost.

The importer sends at most one request per second; `--request-interval` makes it
slower. Responses are cached in `papers/.openalex-cache/`: works for 180 days,
searches and lists of citing papers for 30, and works that OpenAlex did not have
for 7. `--refresh` ignores the cache. `--mailto` sends OpenAlex a contact
address. A run that fails leaves only the cache behind.

The summary lists papers that were not found in OpenAlex. Add the DOI in Zotero
and import again, or add a line `<citekey><TAB><work ID>` to `openalex.lock`,
with a work ID such as `W2741809807`. The importer does not search again for a
paper you have set this way.

## The papers directory

```text
papers/
├── bibliography.bib       one entry per paper
├── files/<citekey>.pdf    the PDF of each paper
├── citekeys.lock          the citekey of each paper
├── collections.lock       the short name of each Zotero collection
├── renames.lock           old citekeys and their replacements
├── merges.lock            duplicates found only through an old entry's URL
├── pdfs.lock              source and SHA-256 of each PDF that `bib` added
├── citation-network.gexf  the citation network
├── openalex.lock          the OpenAlex work ID of each paper
└── .openalex-cache/       saved OpenAlex responses
```

Files appear when there is something to put in them. Keep the lock files: later
runs need them to give each paper the same citekey. A run is refused if
`renames.lock` is there without `citekeys.lock`.

Each entry from Zotero lists its collections in the `cg-collections` field. A
comment at the top of the bibliography gives the name of each collection.

## More information

- [Design documents](https://github.com/prasadtalasila/chitragupta-importer/tree/main/docs/superpowers/specs)
  and [decisions](https://github.com/prasadtalasila/chitragupta-importer/tree/main/docs/adr)
- [Glossary](https://github.com/prasadtalasila/chitragupta-importer/blob/main/GLOSSARY.md)
- [Developer guide](https://github.com/prasadtalasila/chitragupta-importer/blob/main/DEVELOPER.md)
