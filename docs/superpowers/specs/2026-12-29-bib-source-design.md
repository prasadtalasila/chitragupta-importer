# A BibTeX file as a source, with PDFs from arXiv

## Intent

A user who has a `.bib` file and no reference manager library gets a
`papers/` directory chitragupta reads. OpenAlex identifies each entry and
arXiv supplies its PDF. An entry without a PDF is left out, with a reason
(ADR-0005).

## Goals

- A command: `chitragupta-importer bib --bib refs.bib --out papers
  [--dry-run]`, with `OPENALEX_API_KEY` set.
- Downloads from arXiv only.
- Citation fields from the user's bibliography, gaps filled from OpenAlex.
- Citekeys kept wherever they are safe.
- One source per run, `zotero` or `bib`, updating the same `papers/`.

## Non-goals

- PDFs from publishers, ResearchGate, SSRN or other repositories. Revisit
  once this feature is mature.
- PDFs already on the user's disk: the `file` field is ignored.
- Both sources in one run.
- Collections, and fields inherited through `crossref`.

## Anti-goals

- Following a URL taken from the bibliography or from OpenAlex.
- Writing outside `--out`.
- A guessed match, or an entry left out without a reason.

## Refusals

A refused run exits 1 and writes no bibliography or lock other than what
"Downloading" allows.

- `OPENALEX_API_KEY` is missing or rejected.
- `--bib` cannot be read, or resolves inside `--out`.
- Two entries have the same citekey, or end up with the same arXiv ID.
  Both citekeys are listed.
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
- The same paper (DOI, arXiv ID or PDF hash) keeps one entry, Zotero's. A
  `bib` run skips it. A `zotero` run drops the bib entry: a new Zotero item
  takes over its citekey, and one that already has a key gets a rename.
- The same citekey for a different paper gives the newcomer a suffix
  (`-1`). No rename is recorded, since the old key is another paper's.
- `zotero --bootstrap` still needs a new citekey lock, so to use both
  sources, bootstrap before the first `bib` run.

## Matching

Each entry is matched as the `network` command matches a corpus paper
(ADR-0012): by DOI, then arXiv ID, then a title search accepting exactly
one agreeing candidate. The bib's DOI is only a lookup key, after a format
check. A candidate whose DOI differs from the bib's is not accepted.

The arXiv ID is OpenAlex's `ids.arxiv`; for a published paper the `doi`
field holds the journal DOI, so it is not used for this. When OpenAlex
gives none, the entry's `eprint` or arXiv URL is used and the summary says
the ID came from the bibliography. Either way the ID must match, in full:

```text
\d{4}\.\d{4,5}            new style
[a-z-]+(\.[A-Z]{2})?/\d{7}   old style
```

A version suffix is removed, so arXiv serves the latest version.

## Downloading

The URL is built as `https://export.arxiv.org/pdf/<id>`; arXiv asks
programs to use that host.

- HTTPS only, and the host must be exactly `arxiv.org` or
  `export.arxiv.org`, on port 443, without user info. The same check
  applies to each redirect before it is followed; at most 3.
- One connection, at least 3 seconds between requests. arXiv states this
  for its APIs; applying it to PDFs is our conservative choice.
- A 403 stops the run.
- The body is streamed to a temporary file, at most 100 MiB and 300
  seconds, and must start with `%PDF-`.
- The request carries no key, cookie or email address. The downloader is
  separate from the OpenAlex transport, whose URLs carry the API key.

Each PDF is recorded in `papers/arxiv.lock` as soon as it is in place:
`<citekey><TAB><arXiv ID><TAB><SHA-256>`. A later run does not download a
file whose hash still matches its line, so a failed run can be resumed.

Private-address checks are not needed: no host comes from outside input.

## Entry metadata

| Data | Source |
| :--- | :--- |
| Citekey | the bib, if safe |
| Title, authors, venue and other citation fields | the bib |
| Missing fields | OpenAlex, escaped as plain text |
| DOI and arXiv ID | OpenAlex; the bib's when OpenAlex has none |
| `file` | generated: `files/<citekey>.pdf` |

Only the names in `bibtex.FIELD_ORDER`, plus `eprint` and
`archiveprefix`, are copied from the bib. `file`, `cg-*`, unknown fields
and all `@comment` blocks are dropped. `month` must be a month name or
number.

A bib value is LaTeX. It is kept when its braces pair and every command in
it is an accent, a special letter, an escaped character or one of `\emph`,
`\textit`, `\textbf`, `\textsc`, `\texttt`, `\textsubscript` and
`\textsuperscript`. Otherwise the whole value is escaped as plain text
(`bibtex._escape`) and the summary names the entry and field. `url` and
`doi` use `_encode_unpaired_braces`.

OpenAlex requests add `ids` and `biblio` to the selected fields, in this
command only, so the `network` command's cache stays valid.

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
├── arxiv.lock          new: citekey, arXiv ID, PDF hash
├── .openalex-cache/
└── files/<citekey>.pdf
```

A PDF no entry names is reported as unreferenced. An entry with a matching
`arxiv.lock` line stays included when OpenAlex no longer matches it.

## Summary

Counts of entries included and left out, then one line per entry to check:

- left out: `no match`, `ambiguous match`, `no arXiv ID`,
  `download failed`, `not a PDF`, `rejected redirect`, `too large`;
- arXiv ID taken from the bibliography;
- preprint of a published paper (the entry has a journal or booktitle):
  quotes and page numbers may differ from the version cited;
- retracted, by OpenAlex's flag (the entry is still included);
- renamed citekey, and fields escaped as plain text.

`--dry-run` queries OpenAlex, keeping responses in memory, and neither
downloads nor writes. It cannot report download failures.

## Testing

Fake transports for OpenAlex and arXiv; no test goes online. Each security
rule has a test that fails without it: a redirect to `evil-arxiv.org`, to
`http:` and to `file:`; a malformed ID; an oversized and a non-PDF body; a
`files/` symlink leaving `--out`; hostile `file`, LaTeX and `@comment`
input.

## Versioning

MINOR: a new command and a new optional file. `zotero` changes only in
directories that hold bib entries. `PROJECT.md`'s
output contract, the README and the glossary change with the
implementation, and ADRs record the arXiv-only and mixed-metadata choices.

## Approaches considered

- **Entries built wholly from OpenAlex:** drops hostile input but loses
  the user's corrections, and OpenAlex's data is third-party too.
- **OpenAlex's `pdf_url` or `oa_url`:** finds more PDFs, but follows
  addresses the importer does not control.
- **arXiv only, URL built from a checked ID (chosen).** Fewer PDFs, one
  trusted host.
