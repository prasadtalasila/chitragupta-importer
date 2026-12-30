# Citation network for chitragupta

## Intent

The owner wants to answer two questions about the corpus in
`papers/bibliography.bib`:

- **What am I missing?** Papers outside the corpus that many corpus papers
  cite, and papers outside the corpus that cite many corpus papers (a recent
  survey citing a dozen corpus papers is a strong lead).
- **What can I lean on?** Corpus papers that are influential, and so a more
  reliable source of ideas.

The importer builds a citation network and writes it next to the
bibliography as `papers/citation-network.gexf`. chitragupta reads the file and
displays the network to the user. Zotero holds no citation data, so the
citations come from OpenAlex, looked up per paper.

## Goals

- A new command, `chitragupta-importer network --out papers`, that reads
  `papers/bibliography.bib`, queries OpenAlex and writes
  `papers/citation-network.gexf`, written with networkx.
- Nodes: every corpus paper (by citekey, matched or not), the outside papers
  corpus papers cite, and the outside papers that cite corpus papers.
- Edges: from the citing paper to the cited one, among corpus papers and
  between corpus and outside papers.
- Node attributes that add to the bibliography rather than repeat it
  (ADR-0010): global citations, field-normalised impact, recent citations,
  retraction, work type and subfield; full metadata only for outside papers.
  Citations from within the corpus are derived from the edges by the reader.
- Bounds that keep the network small, settable on the command line.
- A list of corpus papers that could not be matched, with the reason and what
  would fix it.
- A benchmark of the bounds at 50, 100 and 200 on the owner's library.

## Non-goals

- Drawing the network. chitragupta does that.
- Edges between two outside papers.
- Adding an outside paper to the bibliography, the citekey lock or
  `files/`. An outside paper becomes citable only through the reference
  manager: catalogue it, then run an import.
- Building the network inside an import run (option B, rejected below).
- Parsing reference lists from PDFs (chitragupta's GROBID proposal, which the
  owner is abandoning).

## Anti-goals

- Swamping OpenAlex: requests are paced and retries back off.
- An API key in any file the importer writes, or in its output.
- A guessed match. A corpus paper whose OpenAlex match is uncertain stays
  unmatched and is reported. It does not link to the wrong work.
- An import run that needs the network. `zotero` stays fully offline.

## Approaches

- **A. A separate `network` command (chosen).** It reads the bibliography the
  last import run wrote. Import runs stay offline and fast; the network is
  rebuilt when the owner chooses, and a slow or failing OpenAlex cannot block
  an import.
- **B. A `--network` option on `zotero`.** It would use the items already
  in memory, so the network could not lag the bibliography, but every import
  run with it goes online, takes minutes, and can fail because of OpenAlex.
- **C. A local copy of the OpenAlex snapshot.** No web calls, but hundreds of
  GB to download and keep current for a corpus of about 600 papers. Dropped.

The owner chose A.

## Decisions

Recorded in ADR-0010 (the network file), ADR-0011 (OpenAlex access) and
ADR-0012 (matching and `openalex.lock`).

### Input

The corpus is the entries of `papers/bibliography.bib`, parsed with
`bibtexparser` (already a dependency). The command reads no reference
manager's files. Fields used: the citekey, `doi`, `title`, `author`, `year`,
and the venue from `journal`, else `booktitle`. A missing bibliography
refuses the run.

### Matching (ADR-0012)

For each corpus paper, in order:

1. **Pinned.** `papers/openalex.lock` has a line for the citekey: use it.
2. **DOI.** Fetch `/works/doi:<DOI>` with the normalised DOI
   (`normalise.normal_doi`) from the `doi` field or, failing that, from a
   `doi.org/10.…` link in `url`. A single-work fetch is free.
3. **arXiv.** Without a DOI, or when OpenAlex does not know it, fetch
   `/works/arxiv:<id>` with an arXiv identifier from `url`, `eprint`,
   `journal` or `note` (`arxiv.org/abs/<id>`, `arxiv.org/pdf/<id>`,
   `arXiv:<id>`). Also free.
4. **Metadata search.** Only when steps 2 and 3 found nothing, search
   OpenAlex by title. This is the one paid matching step. Accept a candidate
   only when all of these agree:
   - the normalised title (`normalise.normal_title`) is equal;
   - the first author's surname is equal, ignoring case and diacritics.
     OpenAlex gives only a display name, so both sides are compared by
     their last word ("Jan van der Berg" and "van der Berg, Jan" both give
     `berg`) *(builder's call)*;
   - the year is equal or one apart (a preprint and its publication);
   - the venue agrees when both sides have one (the owner's choice): after
     lower-casing, dropping punctuation, years, numbers and filler words
     (`proceedings`, `international`, `conference`, `symposium`, `workshop`,
     `journal`, `transactions`, `ieee`, `acm`, `of`, `the`, `on`, `in`,
     `and`, `for`; the builder may extend the list), at least half of the
     remaining words of the shorter name appear in the longer one.

   Exactly one agreeing candidate is a match. None, or more than one, leaves
   the paper unmatched.

A DOI or arXiv fetch is checked against the title before it is accepted,
since a mistyped identifier can point at another paper: the normalised titles
must be equal, otherwise matching falls through to the next step.

A match from steps 2 to 4 is written to `openalex.lock`, so a paper keeps its
OpenAlex identity on later runs. Later runs retry only the unmatched papers.

Two citekeys matching the same OpenAlex work *(designer's call)*: a lock
line always wins, so a paper's frozen identity is never taken away. All
locked papers are resolved first; a new match (step 2 or 3) whose work is
already held (steps 2 to 4) is unmatched with reason `same-work`, naming the holder. Between
two new matches, the first in citekey order wins. (`--merge-duplicates` makes
this rare.)

**OpenAlex merges works.** When a locked ID now resolves to a different
canonical ID (OpenAlex merged duplicates), the lock line is rewritten to the
canonical ID and the summary counts the rewrites. The paper is the same, only
its OpenAlex name changed, as with a citekey rename. A locked ID that OpenAlex
no longer knows at all leaves the paper unmatched with reason `lock-id-gone`,
and its line stays for the owner to correct *(designer's call)*.

### `papers/openalex.lock`

Private to the importer, like the other locks. `<citekey><TAB><OpenAlex ID>`
lines (`W` followed by digits), sorted by citekey, LF line endings, written
atomically. The owner may add or correct a line by hand to pin a match. A
malformed line (no tab, a bad ID, a citekey listed twice, an ID listed
twice) refuses the run. Lines whose citekey is not in the bibliography are
kept, since a dormant item may come back. When the bibliography's
`cg-renames` block renames a citekey that has a lock line, the line is
carried over to the new citekey, unless the new citekey already has a line of
its own, which then wins *(designer's call)*.

### Unmatched papers

Each corpus paper without a match is recorded with a reason:

| Reason | Meaning |
| :--- | :--- |
| `id-not-found` | The DOI or arXiv ID is not in OpenAlex (or names a paper with another title), and the search found no match either |
| `no-match` | No DOI or arXiv ID, and no search candidate agreed on every rule |
| `ambiguous` | More than one candidate agreed |
| `missing-fields` | Title or first author is empty, so metadata matching could not run |
| `same-work` | Another citekey already matched the same work |
| `lock-id-gone` | The OpenAlex ID pinned in `openalex.lock` no longer exists |

The record also lists which of `doi`, `title`, `author`, `year` and venue
are empty, and, for `ambiguous`, up to three candidates (OpenAlex ID, title,
year, venue). It goes on the citekey's node in the network file
(`matched=false`, `unmatched_reason`, `missing_fields`, `candidates` as
`W…; W…`, and for `same-work` the holder as `same_work_as`), so chitragupta
can show it, and the terminal summary prints the count per reason and the
first few citekeys, a `same-work` one as `<citekey> (same work as <holder>)`. The fixes, in order of preference: add the DOI in Zotero and run
an import (this also fixes the bibliography); or pin the right OpenAlex ID in
`openalex.lock`.

### Building the network

1. Each matched corpus work's record, with its `referenced_works` and the
   fields behind the node attributes (`cited_by_count`, `fwci`,
   `counts_by_year`, `is_retracted`, `type`, `primary_topic.subfield`),
   comes from its free single-work fetch (step 2 or 3 of
   matching, or `/works/<ID>` for pinned and searched papers).
2. **Corpus edges:** A cites B when B's ID is in A's `referenced_works`.
3. **Cited outside papers:** count, for each outside ID in the corpus's
   `referenced_works`, how many corpus papers cite it.
4. **Citing outside papers:** for each corpus work, fetch up to
   `--max-citing-per-paper` works that cite it, most cited first (the
   owner's choice), one list request per corpus paper. When that list is
   full, fetch as many again, newest first, unless `--max-newest-citing` is 0
   (added in 0.8.0). A shorter list already holds every citing work. Then
   fetch the
   candidates' `referenced_works`, up to 100 IDs per list request
   (`filter=ids.openalex:W…|W…`, `select=id,referenced_works`), and count how
   many corpus papers each cites, so the count is exact, not limited to the
   per-paper lists it appeared in.
5. **Outside papers that are corpus papers.** An outside work whose
   normalised DOI equals a corpus paper's DOI is the corpus paper under a
   second OpenAlex ID: its edges are moved to the corpus node and it is not an
   outside node. An outside work whose normalised title equals an unmatched
   corpus paper's title stays an outside node but carries
   `maybe_corpus=<citekey>`, so chitragupta does not offer the owner a
   paper they already have *(designer's call)*.
6. **Bounds:** each side is counted on its own *(designer's call)*: an
   outside paper is a cited candidate if at least `--min-links` corpus papers
   cite it, and a citing candidate if it cites at least `--min-links` corpus
   papers. Then keep the top `--max-cited` cited and the
   top `--max-citing` citing papers, ranked by that count, ties broken by
   global citation count and then by OpenAlex ID. Only works from the
   most-cited lists compete for the `--max-citing` places. Works from the
   newest lists fill `--max-newest-citing` places of their own, so they never
   push one out: those with at least `--min-links` links, ranked by
   publication year, then by global citation count, then by OpenAlex ID (the
   owner's choice). A paper already kept is skipped, so duplicates do not use
   up places. There is no limit on age, and a future year ranks first.
7. Fetch the outside papers kept, up to 100 per list request: the same
   attribute fields as in step 1, plus title, first three authors, year,
   venue, DOI and `open_access.oa_url`. A corpus node carries no title,
   authors, venue or DOI: the bibliography holds them under the same citekey.
   Its `year` comes from the bibliography.

A paper that both cites and is cited by corpus papers is one node, counted
under both rankings.

Known limit: a paper that is neither among the most cited nor among the newest
works citing any corpus paper is never seen. For a corpus paper cited thousands
of times, the newest list covers only days or weeks, and mostly holds works
with a future publication date (forthcoming journal issues). They are kept:
they are real citing works, and a filter on today's date would change the
request, and so miss the cache, every day.

### Bounds

| Option | Default | Meaning |
| :--- | :--- | :--- |
| `--max-cited` | 50 | Outside papers kept that corpus papers cite |
| `--max-citing` | 50 | Outside papers kept that cite corpus papers |
| `--max-citing-per-paper` | 50 | Citing works fetched per corpus paper: the most cited, then the newest |
| `--max-newest-citing` | 20 | Newest outside papers kept that cite corpus papers, besides those |
| `--min-links` | 3 | Corpus papers an outside paper must link to |

Corpus nodes are never dropped.

### `papers/citation-network.gexf` (ADR-0010)

ADR-0010 holds the graph, the full attribute table, and the comparison with
chitragupta's topic JSON and the app's `data.js`. In short:

- A networkx `DiGraph` written with networkx's GEXF writer (GEXF 1.2),
  UTF-8, atomically (`write.py`'s temp-file-and-replace).
- Node ID: the citekey for a corpus paper, the OpenAlex ID for an outside one
  (labelled `<surname> <year>`). An edge runs from citing to cited and has no
  attributes. No "similar work" edges.
- An unknown value is left off the node; a list is joined with `; `. networkx
  refuses both `None` and lists.
- `<meta><description>` holds `key=value` lines: `format=cg-citation-network`,
  `version=1`, `bibliography_sha256=<hex>` (SHA-256 of `bibliography.bib`'s
  bytes when built) and one line per bound. The importer adds the element to
  `GEXFWriter`'s tree after `add_graph` and before `write`, since networkx
  drops graph attributes (checked with networkx 3.7).
- Nodes are added in ID order and edges in `(source, target)` order, so two
  builds from the same data differ only in `lastmodifieddate`.
- `citations_recent` sums `counts_by_year` over the current year and the two
  before it.
- The file is optional for chitragupta; a `papers/` without it is valid.
- networkx (`>=3.6,<4`, the range chitragupta uses) becomes a runtime
  dependency.

### Cost

OpenAlex gives $1 of usage a day with a free key. Prices are per 1,000 calls:
a single-work fetch (by OpenAlex ID, DOI or arXiv ID) is free, a list or
filter request $0.10, a search $1. That orders the matching steps: free
identifier fetches first, paid search last. For a corpus of about 600 papers:

| Requests | Count | Cost |
| :--- | :--- | :--- |
| Single-work fetches (matching, corpus records) | ~600 | free |
| Citing lists, one or two per corpus paper | ~600 to 1,200 | ~$0.06 to $0.12 |
| Candidates' references and kept papers' metadata, 100 per request | ~300 to 600 | ~$0.03 to $0.06 |
| Searches, papers with no DOI or arXiv ID | measured | $0.001 each |

A cold build costs about $0.10 to $0.20 plus searches, inside the budget; the
cache makes a rebuild within 30 days almost free. At one request per second a
cold build takes about 25 to 40 minutes. Every list request asks for 100 results per
page where the query allows it.

### OpenAlex access (ADR-0011)

- **API key.** OpenAlex has required a free API key since 13 February 2026.
  The key is read from the `OPENALEX_API_KEY` environment variable and sent
  with each request. It is never written to the cache, the network file, the
  summary or an error message. Without it the run refuses, saying where to
  get one (openalex.org/settings/api).
- **Contact email.** None by default; `--mailto` adds one.
- **What is sent:** DOIs, titles, first-author surnames, years, venues and
  OpenAlex IDs. Nothing else from the bibliography.
- **Pacing.** One request at a time, at most one per second
  (`--request-interval`, default 1.0 seconds). Retried: HTTP 429, any 5xx,
  timeouts and connection errors. Wait for `Retry-After` if given, otherwise
  back off exponentially from 2 seconds; give up after 5 retries on the same
  request. Any other 4xx fails at once *(designer's call)*.
- **HTTP client.** The standard library's `urllib.request`. No new
  dependency.
- **Cache.** Each response is stored in `papers/.openalex-cache/`, one JSON
  file per request, named by the SHA-256 of the request URL with the API key
  removed, holding the time it was fetched. `papers/` is gitignored, so the
  cache needs no ignore file of its own. A cached response is used while it
  is fresh:
  - a work's own record and its references: 180 days;
  - a work OpenAlex does not have (HTTP 404), so it is retried: 7 days;
  - lists of citing works, and search results: 30 days.

  `--refresh` ignores the cache and overwrites it. The cache stays inside
  `papers/`, so the output contract holds.
- **Failure.** If OpenAlex is unreachable, a request fails after its
  retries, or the daily budget runs out, the run exits 1 and writes neither
  `citation-network.gexf` nor `openalex.lock`. The cache keeps every response
  fetched so far, so a rerun the next day resumes from there. Cache writes are
  the one exception to "a refused run writes nothing".

### Command line

```
chitragupta-importer network --out papers
    [--max-cited 50] [--max-citing 50] [--max-citing-per-paper 50]
    [--max-newest-citing 20] [--min-links 3]
    [--request-interval 1.0] [--refresh] [--mailto EMAIL]
```

The summary, printed with `rich` like the import summary: corpus papers
matched (pinned, DOI, metadata) and unmatched per reason, with the first few
citekeys; outside papers seen and kept per side; edges; requests made and
cache hits; the remaining budget when OpenAlex reports it. A refusal prints
one error line and exits 1, as `zotero` does.

### Benchmark

`scripts/benchmark_network.py [--merge-duplicates] ZOTERO_DATA_DIR`, modelled
on `scripts/check_zotero_data.py`. It plans an import run in memory (no
bootstrap, writing nothing, so no citekey is frozen) to get the corpus, then,
for each of 50, 100 and 200, sets all three `--max-*` bounds to that value and
builds the network with a new, empty cache in a temporary directory. It reads
`OPENALEX_API_KEY` from the environment like the command. It prints aggregate
numbers only: requests, budget used, run time, outside nodes, edges and file
size. Not run in CI, output never committed. At one request per second, the
three cold runs together take two to three hours, and up to about $1, the whole
daily budget; run it on a day without another cold build. The defaults stay at 50
whatever the benchmark shows; the numbers inform the owner.

To let the script use another cache directory, the library function takes
the cache directory as a parameter; the CLI always passes
`<out>/.openalex-cache`.

### Versioning and documents

- MINOR bump: a new command and a new optional file. networkx is the one new
  runtime dependency, chosen by the owner.
- A follow-up in chitragupta (not this repository): a GEXF reader, a
  `corpus citations` command (`--missing`, `--influential`, `--paper`,
  `--retracted`, `--json`, `--app`) and a citation view in the cytoscape app.
- ADR-0010, ADR-0011 and ADR-0012 are added; ADR-0001, ADR-0003 and ADR-0007
  get "Amended by" lines.
- `README.md` gains a section on the `network` command and the API key;
  `PROJECT.md`'s output contract names the new files and the cache.
- Tests never touch the network: the HTTP layer is replaced by a fake that
  serves recorded responses.

## Left to the builder

- Module layout, within the 250-line and 25-statement limits.
- The exact OpenAlex query parameters (`filter=doi:…|…`,
  `filter=cites:W…`, `sort=cited_by_count:desc`, `select=`, title search).
  Check each against the current OpenAlex documentation, which changed in
  2026; the budget figures there disagree between pages.
- How "budget exhausted" shows up in OpenAlex's responses, and reading the
  remaining budget from its headers.
- The summary's layout.
