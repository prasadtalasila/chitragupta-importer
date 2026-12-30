# chitragupta-importer

Reads a reference manager's library (its database and attachment
storage) and writes one consistent `papers/` directory for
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
PDF.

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
└── files/
    └── <citekey>.pdf     the item's main PDF
```

Each entry lists the slug paths of the collections its item is directly in,
in `cg-collections`; the name table (a `@comment{cg-collections v1 ...}`
block at the top) gives each slug path its collection's own name.

The design is in
[docs/superpowers/specs/2026-11-13-zotero-importer-design.md](https://github.com/prasadtalasila/chitragupta-importer/blob/main/docs/superpowers/specs/2026-11-13-zotero-importer-design.md).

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
│                                               for each library paper, by     │
│                                               citations and again by date.   │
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
outside papers that cite them. For each library paper the importer fetches
its most cited citing papers and, if there are more than those, its newest
ones, so that a recent survey can appear before it is widely cited. Four
bounds keep the network small:

| Option | Default | Bounds |
| :--- | :--- | :--- |
| `--max-cited` | 50 | outside papers cited by the library |
| `--max-citing` | 50 | outside papers citing the library |
| `--max-citing-per-paper` | 50 | citing papers fetched per library paper, by citations and again by date |
| `--min-links` | 3 | links to the library an outside paper needs |

OpenAlex prices requests by kind: looking up one work is free, a list costs
$0.10 per 1,000 requests and a search $1 per 1,000. For 600 papers, a cold build
costs about $0.10 to $0.20 plus its searches; the daily budget is $1. The summary prints the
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
