# chitragupta-importer

Reads a reference manager's library (its database and attachment
storage) and writes one consistent `papers/` directory for
[chitragupta](https://github.com/prasadtalasila/chitragupta). chitragupta
reads only that directory and never learns the importer exists.
Zotero is the first supported reference manager.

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

An import run reads the personal library only; `zotero.sqlite` is opened
read-only and nothing is written outside `--out`. It prints a summary: a
table of counts (included items, left-out items by reason, new citekeys,
duplicates, the bootstrap counts and dropped citekeys, citekey renames,
files in `papers/files/` it did not write), then one line per collection
change, duplicate, dropped citekey, citekey rename, unreferenced file and
skipped library. A
refused import run writes nothing, prints `Error:` and one problem per line
to stderr and exits 1. In a terminal the output is coloured; piped or
redirected it is plain text.

Duplicate items in the library are items with the same item type, the same
title ignoring case and punctuation, and a shared DOI, URL or identical PDF;
when bootstrapping, an existing entry whose URL matches several items that
its title cannot tell apart makes those items duplicates too. By default an
import run that finds duplicates lists each group (item IDs and titles),
writes nothing and exits 1. `--merge-duplicates` merges each group, as a
Zotero merge would.

The survivor is the item with its own PDF (among several, the one added
first); it gains the others' collections and tags, and their attachments
only when it has no PDF of its own. Each other item is reported as
`duplicate <item ID> of <item ID>` and gets no entry and no citekey. When
the bibliography given to `--bootstrap` has several entries for one item
(a survivor merged here, or an item whose copies were already merged in
Zotero), one citekey is frozen and the summary lists the others as
`dropped citekey: ...`, so drafts citing them can be updated; a dropped
citekey is retired in the citekey lock and never given to another item. A
later merge in Zotero that keeps the same item keeps the frozen citekey.

A bootstrap freezes citekeys only. It never copies a field from the old
bibliography: the new `bibliography.bib` is written from Zotero's current
data. Entries of the old bibliography that do not become an included entry
are counted:

- *unmatched*: no item matched by PDF, DOI, URL or title. Nothing is frozen
  for the entry.
- *not included*: the entry's item has no PDF (see the left-out counts), so
  it gets no entry in the new bibliography. Its citekey is frozen as a
  dormant citekey: no other item can take it, and the item gets it back
  once it has a PDF.
- *dropped*: another entry for the same item was frozen (see above).

Fields can differ between the two bibliographies for these reasons: notes
and annotations are not imported (an old `annote` has no counterpart),
values are written as Zotero stores them (an ISBN without hyphens), and the
item was edited in Zotero after the old bibliography was exported.

A new citekey is `<first creator's last name>_<first title word>_<year>`,
shortened to at most 20 characters before any clash suffix: the creator
part keeps at most 10 characters and the title word what is left, each cut
after a whole word (`_` or `-`) when one fits and mid-word otherwise. So
`ostrander_calibrating_2024` becomes `ostrander_calib_2024` and the
institutional author of `committee_on_foundational_research_gaps_..._2024`
becomes `committee_found_2024`. A clash suffix (`-1`, `-2`, ...) can take a
key past 20 characters.

A citekey that a paper leaves behind gets a citekey rename to the key the
paper has now, its successor: a dropped citekey, the key of an item merged
into another (by `--merge-duplicates`, or in Zotero), and a frozen key longer
than 30 characters, which is renamed once to a key from the key rule (its
old spelling stays reserved). Each new rename prints
`renamed citekey: <old> -> <successor>`. The renames are kept in
`renames.lock` and written to a `@comment{cg-renames v1 ...}` block after the
name table, one `<old>\t<successor>` row each, with chains followed to the
last successor and only rows whose successor has an entry. chitragupta
rewrites drafts citing an old key from that block. A rename leaves
`files/<old>.pdf` in place, reported as unreferenced. A dropped citekey's
rename is known only during a bootstrap, so a `papers/` directory
bootstrapped before 0.3.0 gets those rows only by bootstrapping again into
an empty directory. A `renames.lock` without a `citekeys.lock` refuses the
run, since its rows name keys of an earlier lock.

`--dry-run` does everything but write: it creates and changes nothing
under `--out`, refuses whatever a real import run would refuse, and prints
the summary a real import run would print, after a first line
`dry run: nothing written`.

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
[docs/superpowers/specs/2026-11-13-zotero-importer-design.md](docs/superpowers/specs/2026-11-13-zotero-importer-design.md).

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

## Install and develop

The project is managed with [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run chitragupta-importer --version
```

Test, lint and build commands are in [PROJECT.md](PROJECT.md).

## Remote Control daemon

`scripts/rc-daemon.sh` keeps `claude remote-control` running in a detached
tmux session and restarts it when it exits (Claude Code gives up after
10 minutes of persistent errors).

```bash
# one-time: trust the workspace and accept the Remote Control consent
claude remote-control        # answer the prompts, then Ctrl-C

scripts/rc-daemon.sh start   # also: stop | restart | status | attach | log
```

Settings live in `scripts/rc-daemon.env.example`. To change them, copy it to
`scripts/rc-daemon.env` (gitignored) and edit the copy, or override one
setting per run: `RC_NAME=other scripts/rc-daemon.sh start`.
Needs `tmux`, `claude` and `python3` on `PATH`.
