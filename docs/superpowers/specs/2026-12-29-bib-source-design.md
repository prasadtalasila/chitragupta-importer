# A BibTeX file as a source, with PDFs from OpenAlex and arXiv

## Intent

A user who has a `.bib` file and no reference manager library gets a
`papers/` directory chitragupta reads. OpenAlex identifies each entry and
supplies the PDF when it holds a copy; arXiv is the fallback. The user's
own PDFs, when given, come before both (ADR-0015). An entry
without a PDF is left out, with a reason (ADR-0005).

## Goals

- A command: `chitragupta-importer bib --bib refs.bib --out papers
  [--pdf-dir pdfs] [--dry-run]`, with `OPENALEX_API_KEY` set.
- Downloads from two fixed hosts only: OpenAlex's own copies first, then
  arXiv.
- Citation fields from the user's bibliography, gaps filled from OpenAlex.
- Citekeys kept wherever they are safe.
- One source per run, `zotero` or `bib`, updating the same `papers/`.

## Non-goals

- Downloads from publishers, ResearchGate, SSRN or other repositories.
  Revisit once this feature is mature.
- PDFs of the user's outside the one folder given with `--pdf-dir`.
- A run without `OPENALEX_API_KEY` when every entry has a local PDF.
- Both sources in one run.
- Collections, and fields inherited through `crossref`.

## Anti-goals

- Following a URL taken from the bibliography or from OpenAlex.
- Writing outside `--out`.
- Reading a file because the bibliography names its path.
- A guessed match, or an entry left out without a reason.

## Refusals

A refused run exits 1 and writes no bibliography or lock other than what
"Downloading" allows.

- `OPENALEX_API_KEY` is missing or rejected.
- `--bib` cannot be read, or resolves inside `--out`.
- `--pdf-dir` and `--out` are the same or one is inside the other.
- `citekeys.lock` lists `bib:` IDs and `bibliography.bib` is missing or
  cannot be parsed: rebuilding would drop those entries.

## Updating an existing `papers/` directory

The lock's item ID (`bib:` or `zotero:`) says which source owns an entry. A
run writes its own source's entries and carries the others over as they
are, with their PDFs, collections and renames.

- A `bib` run adds and updates, never removes, so several bib files can be
  fed in over time. To remove a bib entry, delete it from
  `bibliography.bib`; its citekey stays reserved. An input that still
  holds the entry adds it again.
- A `zotero` run rebuilds the Zotero entries as before.
- The same paper has the same title and shares a DOI, arXiv ID or PDF hash
  (a `bib` run knows no hash before it downloads). Between Zotero and a bib
  file, the same title, authors and year are enough. It keeps one entry, and
  Zotero always wins: a `bib` run skips it. A `zotero` run drops the bib entry: a new Zotero item
  takes over its citekey, and one that already has a key gets a rename.
- The same citekey for a different paper gives the newcomer a suffix
  (`-1`). No rename is recorded, since the old key is another paper's.
- Two entries of one bib file that are the same paper: the first is kept, the
  second is skipped and listed, with no rename.
- The two sources can come in either order. `zotero --bootstrap` accepts a
  citekey lock that holds only `bib:` IDs (and their pseudo IDs), and
  refuses one with `zotero:` IDs as before. If the old bibliography gives a
  citekey to a different paper than the bib entry holding it, the run is
  refused and both are named: a suffix would leave drafts citing the wrong
  paper.

## Local PDFs

With `--pdf-dir`, an entry's `file` field may name a PDF of the user's; without
it the field is ignored. The bibliography is untrusted, so the field is only a
name to look for in the folder:

- The value is a bare name or `desc:name:mime`, several separated by `;`. The
  first name ending in `.pdf` is taken.
- A name that starts with `.`, or holds an unprintable character or one of
  ``/ \ : $ % ~ * ? [ ] { } ` ! < > | "``, is refused. That leaves no path, no
  subdirectory, no URL and nothing a shell would expand; nothing is expanded.
- The file must be a regular file. It is looked at without following a
  symlink, opened, and compared with the open file, so one swapped for a
  symlink in between is refused too.
- It must start with `%PDF-` and hold at most 100 MiB. The copy checks all of
  this again.

The local PDF is used before OpenAlex and arXiv, and replaces one downloaded
earlier. OpenAlex is still asked about the entry, to fill in fields. When it has no
match, the entry is written from the user's own fields, provided it has a title.
A PDF that cannot be used is noted with the reason, and the entry goes on as if
it named none.

The PDF's hash identifies the paper together with its title. When only the PDF
of an entry changes, its citekey, title, authors and year show that it is the
same paper, unless the DOIs differ.

A name need not match the citekey: both come from the same file, so requiring it
would add no safety, and a citekey such as `DBLP:conf/x` cannot be a file name.

## Matching

Tried on 20 real entries, the `network` rules (ADR-0012) found 9 of the 18
papers OpenAlex has: they compare venues, and OpenAlex names the book
series, not the conference. This command uses its own rule:

1. Decode the entry's LaTeX (`\_`, accents) and read `&` as `and`.
2. Look up the DOI, then the arXiv ID; the title must agree.
3. Else search by title. Accept a work when the title, the number of
   authors and every surname agree, the years differ by at most 2 and the
   DOIs do not conflict. The venue is not compared.
4. If several works pass, they are versions of one paper. Take one with a
   PDF, at OpenAlex or arXiv; then a published one before a preprint, then
   one whose PDF OpenAlex holds, then the latest year. The arXiv ID of
   another version is used when only one is known. The summary names the
   version taken, unless it only won over a preprint.

Authors are read from `raw_author_name`, the name as printed. OpenAlex's
`display_name` is a profile name and often differs from it. The `network`
rules stay as they are here.

The arXiv ID is OpenAlex's `ids.arxiv`; for a published paper the `doi`
field holds the journal DOI, so it is not used for this. When OpenAlex
gives none, the entry's `eprint` or arXiv URL is used and the summary says
the ID came from the bibliography. Either way the ID must match, in full:

```text
\d{4}\.\d{4,5}            new style
[a-z-]+(\.[A-Z]{2})?/\d{7}   old style
```

A version suffix is removed, so arXiv serves the latest version.

OpenAlex can link a different work: 2 of the 6 arXiv IDs in the first 20
entries were a version with another title. Before any arXiv download, the
titles of the IDs needed are read from arXiv's API
(`export.arxiv.org/api/query`) and must agree with the entry's. An ID that
fails is not used, unless the entry's own `eprint` names it.

OpenAlex's copies get no such check, since reading a title from a PDF needs
a new dependency. The work's own title has already been matched, and all 15
trial copies were right.

## Downloading

For an entry without a local PDF, each source is tried in this order. The first
that passes is used:

1. OpenAlex's copy of the matched work, when `has_content.pdf` is true.
2. arXiv, when the entry has an arXiv ID that passed the title check.

On the 33 trial entries OpenAlex held 15 PDFs, all the right paper. arXiv
gave 6, one of them not held by OpenAlex, so 16 together.

### Both hosts

- The URL is built from a checked ID, never copied from a response.
- HTTPS only, port 443, no user info, and an exact host name.
- One request at a time across both hosts, at least 10 seconds apart. In
  the trial, four parallel downloads were refused after ten files. OpenAlex's
  metadata requests go to another host and stay one second apart.
- The body is streamed to a temporary file, at most 100 MiB and 300
  seconds, and must start with `%PDF-`.
- No cookie or email address is sent. The downloader is separate from the
  OpenAlex transport, whose URLs carry the API key.

Private-address checks are not needed: no host comes from outside input.

### OpenAlex

- The URL is `https://content.openalex.org/works/<id>.pdf`, and the ID must
  match `W\d+` in full.
- The API key goes in the `Authorization` header, so it is in no URL or
  error message. It is sent to this host only.
- Every redirect is rejected; the trial saw none.
- A 429 asking for at most 60 seconds is waited out, up to 5 times. A longer
  one means that the daily allowance is spent (see below).
- A 401 or 403 stops the run: the key was rejected.
- A 404, a rejected redirect, a non-PDF or an oversized body falls back to
  arXiv.

A download costs $0.01 and the free allowance is $1 a day, shared with the
`network` command, so about 100 PDFs a day. The run prints the number of
downloads and their cost before the first one. When the allowance is spent,
the run writes the entries it has and leaves out the rest with the reason
`OpenAlex allowance spent`; the next day's run adds them. They do not fall
back to arXiv, which would make the copy depend on the day.

OpenAlex grants no rights to the PDFs: each keeps its own copyright. The
README says so.

### arXiv

- The URL is `https://export.arxiv.org/pdf/<id>`; arXiv asks programs to
  use that host.
- A redirect is followed only to `arxiv.org` or `export.arxiv.org`, at most
  3 times, with the checks above applied each time.
- No key is sent. After a 403 arXiv is not asked again in this run; the
  entries that needed it are left out with the reason.

### Record of downloads

Each PDF is recorded in `papers/pdfs.lock` as soon as it is in place:
`<citekey><TAB><source><TAB><SHA-256>`, where the source is
`openalex:W…`, `arxiv:…` or, for a local PDF, `local`. A later run does not download a file whose
hash still matches its line. A failed run can therefore be resumed, and an
arXiv copy is not replaced when OpenAlex gains one.

A `zotero` run that takes over an entry leaves its line. When only the PDF showed
that the two are one paper, the line is what tells a later `bib` run so, even
after Zotero's PDF has changed.

## Entry metadata

| Data | Source |
| :--- | :--- |
| Citekey | the bib, if safe |
| Title, authors, venue and other citation fields | the bib |
| Missing title, authors and year | OpenAlex, escaped as plain text |
| Missing volume, number, pages, publisher and journal | OpenAlex, only from the version cited |
| `oa_url`, `pdf_url` | OpenAlex; written for the reader, never fetched |
| DOI and arXiv ID | OpenAlex; the bib's when OpenAlex has none |
| `file` | generated: `files/<citekey>.pdf` |

The work matched can be another version than the one cited, chosen because
it has a PDF. Its volume, number, pages, publisher and journal would then
give a false citation, so they are filled in only when the DOIs are equal, or
when the bib's year is missing or the work's, and both or neither are reports
(`techreport` or `report` in the bib, `report` at OpenAlex). Otherwise the
summary names the version and the fields left out. The DOI and links are
still written, since they point to the PDF held.

A missing `booktitle` is reported, not filled: OpenAlex gives the series.
Links must be `http` or `https`.

Only the names in `bibtex.FIELD_ORDER`, plus `organization`,
`howpublished`, `eprint` and `archiveprefix`, are copied from the bib.
`file`, `cg-*`, unknown fields and all `@comment` blocks are dropped.
`month` must be a month name or number.

A bib value is LaTeX. It is kept when its braces pair, counted both with
and without `\{` and `\}` (parsers differ on these), and every command in
it is an accent, a special letter, an escaped character, `\url` or one of
`\emph`, `\textit`, `\textbf`, `\textsc`, `\texttt`, `\textsubscript` and
`\textsuperscript`. A bare `&`, as in `Taylor & Francis`, becomes `\&`.
Otherwise the whole value is escaped as plain text
(`bibtex.escape`) and the summary names the entry and field. `url` and
`doi` use `encode_unpaired_braces`.

OpenAlex requests add `ids`, `biblio` and `has_content` to the selected
fields, in this command only, so the `network` command's cache stays valid.

A field longer than 2,000 characters (`abstract` 20,000, `author`
100,000) is dropped and reported, not cut, since a cut can unbalance
braces. This guards against size only: `\input{x}` is 9 characters, so the
command allowlist is what stops macros.

## Citekeys

The lock's item ID is `bib:<citekey in the input>`. A citekey that passes
`citekey_problem` and is at most 30 characters is frozen as it stands.
Otherwise the key rule gives a new one, recorded in `renames.lock`.

The `cg-renames` block cannot carry a row whose old key is unsafe, so
drafts citing such a key, for example `DBLP:conf/...`, are **not**
rewritten automatically. The summary lists each `old -> new` pair for the
user to apply.

## Writing

Every destination, including locks, the cache and `files/`, is resolved
and must be inside the resolved `--out`; anything else refuses the run.
The check is against `--out`, not `files/`, so a `files/` symlink that
leaves `--out` is caught.

```text
papers/
├── bibliography.bib
├── citekeys.lock
├── renames.lock
├── pdfs.lock           new: citekey, PDF source, PDF hash
├── .openalex-cache/
└── files/<citekey>.pdf
```

A PDF no entry names is reported as unreferenced. An entry imported before
stays in the bibliography when OpenAlex no longer matches it.

## Summary

Counts of entries included, by PDF source, and left out, then one line per
entry to check:

- left out: `no match`, `no PDF at OpenAlex or arXiv`,
  `arXiv title differs`, `OpenAlex allowance spent`, `arXiv refused the
  request`, or the failures of
  both downloads: `download failed`, `not a PDF`, `rejected redirect`,
  `too large`;
- which version was used of a paper OpenAlex lists more than once, or when
  fields were left out because it is not the version cited;
- arXiv ID taken from the bibliography;
- PDF from arXiv for an entry with a journal or booktitle: quotes and page
  numbers may differ from the version cited. OpenAlex does not say which
  version its copy is, so one general line covers those;
- retracted, by OpenAlex's flag (the entry is still included);
- skipped: already from the library, or a second copy of a paper;
- same title as a Zotero entry, but no shared identifier;
- renamed or suffixed citekey, and fields escaped as plain text.

`--dry-run` queries OpenAlex and arXiv's API, keeping responses in memory,
and neither downloads nor writes. It names the PDF source of each entry and
the cost of the downloads, but cannot report download failures.

## Testing

Fake transports for OpenAlex and arXiv; no test goes online. Each security
rule has a test that fails without it: a redirect to `evil-arxiv.org`, to
`http:` and to `file:`; any redirect from OpenAlex; the key absent from
arXiv requests, URLs and messages; a malformed ID; an oversized and a
non-PDF body; a `files/` symlink leaving `--out`; hostile `file`, LaTeX and
`@comment` input.

Local PDFs: every refused kind of name, a symlink, a symlink swapped in, a pipe, a
non-PDF, an oversized file and a folder overlapping `--out`.

## Versioning

MINOR: a new command and a new optional file. `zotero` changes only in
directories that hold bib entries. `PROJECT.md`'s
output contract, the README and the glossary change with the
implementation, and ADRs record the two-host and mixed-metadata choices.

## Approaches considered

- **Entries built wholly from OpenAlex:** drops hostile input but loses
  the user's corrections, and OpenAlex's data is third-party too.
- **OpenAlex's `pdf_url` or `oa_url`:** follows addresses the importer does
  not control.
- **An existing package**, run on the same 33 entries: `opencite` got 10
  PDFs and `paperscraper` 5, reporting 4 of those as failures. Both follow
  redirects to any host. `bibtexautocomplete` downloads nothing; it added
  15 of 21 missing DOIs, which the matching rule above finds in full.
- **arXiv only:** one host and no cost, but 6 PDFs instead of 16.
- **OpenAlex's own copies, then arXiv, with URLs built from checked IDs
  (chosen).** Two fixed hosts and no new dependency.
