# chitragupta-importer

Reads a reference manager's library (its database and attachment
storage) or a BibTeX file and writes one consistent `papers/` directory for
[chitragupta](https://github.com/prasadtalasila/chitragupta). chitragupta
reads only that directory and never learns the importer exists.
Zotero is the first supported reference manager.

## Install

With [uv](https://docs.astral.sh/uv/) installed:

```bash
uv tool install chitragupta-importer
```

## Usage

Find the Zotero data directory (it holds `zotero.sqlite` and `storage/`)
under Zotero Settings → Advanced → Files and Folders. Check the first import
run before writing anything: it freezes the citekeys of an existing
bibliography (for example a Zotero BibTeX export) in a new citekey lock,
merges duplicate items and prints what it would do:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers \
    --bootstrap old.bib --merge-duplicates --dry-run
```

Then run it for real:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers \
    --bootstrap old.bib --merge-duplicates
```

Every later import run reads the locks in `papers/` and needs no
`--bootstrap`:

```bash
chitragupta-importer zotero --data-dir ~/Zotero --out papers --merge-duplicates
```

`chitragupta-importer zotero --help`:

```text
 Usage: chitragupta-importer zotero [OPTIONS]

 Import the personal Zotero library into a papers directory.
 Reads zotero.sqlite read-only, writes the bibliography, the locks and the main
 PDFs under --out, and prints a summary. A refused import run writes nothing
 and exits 1.

╭─ Locations ──────────────────────────────────────────────────────────────────╮
│ *  --data-dir   DIRECTORY  Zotero data directory, holding zotero.sqlite and  │
│                            storage/; only read. Zotero shows it under Zotero │
│                            Settings → Advanced → Files and Folders.          │
│                            [required]                                        │
│ *  --out        DIRECTORY  Papers directory to write; created if missing.    │
│                            Nothing is written outside it. [required]         │
│    --bootstrap  FILE       Existing bibliography whose citekeys to freeze in │
│                            a new citekey lock; first import run only.        │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Behaviour ──────────────────────────────────────────────────────────────────╮
│ --merge-duplicates  Merge each duplicate group into one item instead of      │
│                     refusing the import run.                                 │
│ --dry-run           Print the summary a real import run would print, but     │
│                     write nothing.                                           │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help  Show this message and exit.                                          │
╰──────────────────────────────────────────────────────────────────────────────╯

 Examples

 First import run, checked before anything is written:
   chitragupta-importer zotero --data-dir ~/Zotero --out papers \
       --bootstrap old.bib --merge-duplicates --dry-run

 The same first import run, for real:
   chitragupta-importer zotero --data-dir ~/Zotero --out papers \
       --bootstrap old.bib --merge-duplicates

 Every later import run (no --bootstrap; the locks hold the citekeys):
   chitragupta-importer zotero --data-dir ~/Zotero --out papers \
       --merge-duplicates

 Import a BibTeX file, with PDFs from OpenAlex and arXiv
 (OPENALEX_API_KEY must be set):
   chitragupta-importer bib --bib refs.bib --out papers --dry-run
   chitragupta-importer bib --bib refs.bib --out papers

 Build the citation network from the imported bibliography
 (OPENALEX_API_KEY must be set):
   chitragupta-importer network --out papers
```

An import run reads only the personal library, opens `zotero.sqlite`
read-only and writes nothing outside `--out`. It prints a table of counts,
then one line per change or problem worth checking. A refused run writes
nothing, prints the problems to stderr and exits 1. `--dry-run` prints the
same summary, and refuses for the same reasons, without writing.

**Duplicates** have the same item type and title (ignoring case and
punctuation), and share a DOI, URL or identical PDF. When bootstrapping,
items that one old entry's URL matches and its title cannot tell apart
count too. An import run that finds duplicates lists them and exits 1,
unless `--merge-duplicates` is given.
Merging keeps the item with its own PDF (the oldest, if several); it gains
the others' collections and tags, and their attachments only if it has no
PDF. Groups that only an old entry's URL ties together are kept in
`merges.lock`, so later runs merge them too; delete its line, or the file, to
import the items separately.

**Bootstrap** freezes the citekeys of the old bibliography and copies
nothing else: every field comes from Zotero's current data, without notes
or annotations. Old entries that get no entry of their own are counted as:

- *unmatched*: no item has the same PDF, DOI, URL or title.
- *not included*: the item has no PDF. Its citekey stays reserved, and the
  item gets it back once it has a PDF.
- *dropped*: another entry for the same item kept its citekey. The dropped
  one is never reused.

**New citekeys** are `<first creator's last name>_<first title word>_<year>`,
shortened to at most 20 characters: `ostrander_calibrating_2024` becomes
`ostrander_calib_2024`. A clash adds `-1`, `-2` and so on.

**Renames** point an old citekey to the one its paper has now. They cover
dropped citekeys, merged items and frozen citekeys longer than 30
characters, which are shortened once. They are kept in `renames.lock` and in
the bibliography's `cg-renames` block, from which chitragupta rewrites
drafts. The old `files/<old>.pdf` stays and is reported as unreferenced.
A `papers/` directory bootstrapped before 0.3.0 lacks the renames of dropped
citekeys; to get them, bootstrap again into an empty directory. Keep
`renames.lock` and `citekeys.lock` together: a run with only the first is
refused.

The papers directory:

```text
papers/
├── bibliography.bib      the name table, the renames, then one entry per included item
├── citekeys.lock         item ID -> citekey; a citekey never moves to another item;
│                         a dropped or renamed citekey is `dropped:<citekey>` or
│                         `renamed:<citekey>` -> `<citekey>`
├── collections.lock      collection ID -> segment slug, parent and name
├── renames.lock          old citekey -> successor; written once there is a rename
├── merges.lock           items a bootstrap merged by URL alone, one group per line;
│                         written once there is one
├── pdfs.lock             citekey -> source and SHA-256 of each PDF `bib` added
└── files/
    └── <citekey>.pdf     the item's main PDF
```

Each entry lists the slug paths of the collections its item is directly in,
in `cg-collections`; the name table (a `@comment{cg-collections v1 ...}`
block at the top) gives each slug path its collection's own name.

The design is in
[docs/superpowers/specs/2026-11-13-zotero-importer-design.md](https://github.com/prasadtalasila/chitragupta-importer/blob/main/docs/superpowers/specs/2026-11-13-zotero-importer-design.md).

## BibTeX file

`chitragupta-importer bib` imports a `.bib` file, with your own PDFs if you
have them (see "Your own PDFs" below). It looks each entry up in
[OpenAlex](https://openalex.org) and downloads its PDF from OpenAlex's own
copies, else from arXiv. No other site is contacted. An entry that OpenAlex
does not know, or whose PDF neither has, is left out and listed with the
reason, unless you give its PDF yourself. In a trial on 33 computer science
entries, 16 had a PDF at one of the two.

It needs a free OpenAlex API key in `OPENALEX_API_KEY` (see "Citation
network" below). Check first, then import:

```bash
chitragupta-importer bib --bib refs.bib --out papers --dry-run
chitragupta-importer bib --bib refs.bib --out papers
```

`chitragupta-importer bib --help`:

```text
 Usage: chitragupta-importer bib [OPTIONS]

 Import a BibTeX file, with your own PDFs or those of OpenAlex and arXiv.
 Adds to the papers directory the entries with a PDF in --pdf-dir, and those
 that OpenAlex knows and whose PDF OpenAlex or arXiv holds; lists the others
 with the reason. Never removes an entry, and leaves papers imported from
 Zotero alone. Needs OPENALEX_API_KEY in the environment; a PDF from OpenAlex
 costs $0.01 of the free $1 a day. Downloads are 10 seconds apart.

╭─ Locations ──────────────────────────────────────────────────────────────────╮
│ *  --bib      FILE       BibTeX file to import; only read. [required]        │
│    --pdf-dir  DIRECTORY  Folder of your own PDFs; only read. An entry's file │
│                          field gives the name of a PDF directly inside it,   │
│                          without a path. Without this option the field is    │
│                          ignored.                                            │
│ *  --out      DIRECTORY  Papers directory to update; created if missing.     │
│                          Nothing is written outside it. [required]           │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Behaviour ──────────────────────────────────────────────────────────────────╮
│ --dry-run  Look the entries up and print the summary, but download and write │
│            nothing.                                                          │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help  Show this message and exit.                                          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**Cost and time:** a PDF from OpenAlex costs $0.01 of the free $1 a day, a
title search $0.001, and arXiv is free. The run prints the cost before it
downloads. Downloads are 10 seconds apart, so 50 PDFs take over 8 minutes. If
the day's allowance runs out or the run stops, run the same command again
later: PDFs already in `papers/` are not downloaded again.

**Fields:** your own values are kept, and OpenAlex fills in missing ones and
adds `doi`, `oa_url` and `pdf_url`. Only usual BibTeX fields are copied. A
field that is too long is dropped, and one with a LaTeX command other than
accents and simple formatting is written as plain text; the summary lists both.
A `file` field is used only with `--pdf-dir`, and never copied.

**Your own PDFs:** put them in one folder and name each in its entry's `file`
field:

```bibtex
@phdthesis{smith2020, title = {Tides}, ..., file = {smith-tides.pdf}}
```

```bash
chitragupta-importer bib --bib refs.bib --pdf-dir pdfs --out papers
```

Your PDF is used before OpenAlex or arXiv, and the entry is kept even when
OpenAlex does not know the paper. `OPENALEX_API_KEY` is still needed.
A `.bib` file from someone else could name any file on your computer, so the
field may hold only the name of a file directly inside the folder:

- `smith.pdf`, `:smith.pdf:PDF` and `Full Text:smith.pdf:application/pdf` work.
  Of several files, the first `.pdf` is used.
- A path (`sub/smith.pdf`, `/home/me/smith.pdf`), a symbolic link, a hidden file
  and a name with any of ``/ \ : $ % ~ * ? [ ] { } ` ! < > | "`` are refused.
  Nothing is expanded. Zotero exports paths such as `files/12/smith.pdf`: move
  the PDFs into one folder and shorten the fields, or use the `zotero` command.
- The file must be a PDF of at most 100 MiB.
- The folder and `--out` may not contain each other.

A PDF that is refused is listed with the reason, and OpenAlex and arXiv are
tried instead. Use a folder that holds only papers: a `.bib` file can still
name the wrong PDF in it, so the summary lists each one to check.

**Versions:** when OpenAlex lists a paper more than once, such as a conference
paper and its journal article, the version with a PDF is used; if several
have one, a published version before a preprint, then the latest. The summary
names it.

**With Zotero:** `bib` and `zotero` can update the same `papers/`, in either
order. A paper is the same when its title agrees and either a DOI, arXiv ID or
PDF is shared or the authors and year agree. Zotero always wins: `bib` skips a paper Zotero gave, and `zotero` takes
over an entry from a BibTeX file, with its citekey. If another paper has an
entry's citekey, the entry gets `-1`. `zotero` removes the `pdfs.lock` line of an entry it took
over when its own PDF differs; it deletes no PDF, and lists those no entry
uses. `bib` never removes an entry; to remove
one, delete it from `papers/bibliography.bib`.

**Check yourself:**

- Each PDF keeps its own copyright. Finding it at OpenAlex or arXiv gives you
  no right to share it.
- The importer does not compare the title inside a PDF from OpenAlex.
- A PDF may be a preprint, whose text and page numbers can differ from the
  version you cite.
- A citekey with characters such as `:` or `/` is replaced. chitragupta cannot
  update drafts for these, so the summary lists them to change by hand.

## Citation network

`chitragupta-importer network` builds the citation network of the papers in
`papers/bibliography.bib` from [OpenAlex](https://openalex.org), after an
import run. It writes three things, all inside `--out`:

- `citation-network.gexf`: the network, as GEXF. chitragupta reads it.
- `openalex.lock`: the OpenAlex work ID matched to each citekey.
- `.openalex-cache/`: the cached OpenAlex responses. A failed run writes
  neither of the other two and leaves only this.

OpenAlex needs a free API key from <https://openalex.org/settings/api>.
Put it in the environment as `OPENALEX_API_KEY`; the importer reads it from
there only. Never commit it.

```bash
export OPENALEX_API_KEY=...
chitragupta-importer network --out papers
```

`chitragupta-importer network --help`:

```text
 Usage: chitragupta-importer network [OPTIONS]

 Build the OpenAlex citation network of the imported papers as GEXF.
 Reads bibliography.bib under --out, writes citation-network.gexf and
 openalex.lock beside it, and prints a summary. Needs OPENALEX_API_KEY in the
 environment. A refused run writes nothing and exits 1.

╭─ Locations ──────────────────────────────────────────────────────────────────╮
│ *  --out  DIRECTORY  Papers directory holding bibliography.bib; the network, │
│                      its lock and the response cache are written inside it.  │
│                      [required]                                              │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Bounds ─────────────────────────────────────────────────────────────────────╮
│ --max-cited             INTEGER RANGE [x>=1]  Most papers cited by the       │
│                                               library to keep. [default: 50] │
│ --max-citing            INTEGER RANGE [x>=1]  Most papers citing the library │
│                                               to keep. [default: 50]         │
│ --max-citing-per-paper  INTEGER RANGE [x>=1]  Most citing papers to fetch    │
│                                               for each library paper.        │
│                                               [default: 50]                  │
│ --min-links             INTEGER RANGE [x>=1]  Fewest links to the library an │
│                                               outside paper needs to be      │
│                                               kept. [default: 3]             │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ OpenAlex ───────────────────────────────────────────────────────────────────╮
│ --request-interval  FLOAT RANGE [x>=1.0]  Seconds between OpenAlex requests; │
│                                           at least 1. [default: 1.0]         │
│ --refresh                                 Ignore the response cache and      │
│                                           fetch again.                       │
│ --mailto            TEXT                  Contact email sent to OpenAlex for │
│                                           its polite pool.                   │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --help  Show this message and exit.                                          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

The network holds the library's papers, the outside papers they cite and the
outside papers that cite them. Four bounds keep it small:

| Option | Default | Bounds |
| :--- | :--- | :--- |
| `--max-cited` | 50 | outside papers cited by the library |
| `--max-citing` | 50 | outside papers citing the library |
| `--max-citing-per-paper` | 50 | citing papers fetched per library paper |
| `--min-links` | 3 | links to the library an outside paper needs |

OpenAlex prices requests by kind: looking up one work is free, a list costs
$0.10 per 1,000 requests and a search $1 per 1,000. A cold build costs about
$0.10 plus its searches; the daily budget is $1. The summary prints the
requests made and the estimated cost. The importer makes at most one request
per second (`--request-interval`, never below 1), and a rerun answers from
the cache: single works and ID batches stay fresh for 180 days, citing lists
and searches for 30, and a work OpenAlex did not have is asked for again
after 7. `--refresh` fetches everything again.

Papers the summary lists as unmatched have no OpenAlex work yet. Add the DOI
in Zotero and import again, or pin the ID: add a line
`<citekey><TAB><work ID>` (for example `W2741809807`) to `openalex.lock`.
A pinned ID is never searched for again.

## Development

Setup and maintenance are described in [DEVELOPER.md](https://github.com/prasadtalasila/chitragupta-importer/blob/main/DEVELOPER.md).
