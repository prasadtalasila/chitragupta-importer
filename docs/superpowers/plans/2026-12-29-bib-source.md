# Plan: a BibTeX file as a source

Implements `../specs/2026-12-29-bib-source-design.md`:
`chitragupta-importer bib --bib refs.bib --out papers [--dry-run]`, with
PDFs from OpenAlex's own copies, then arXiv.

Each stage is one pull request and leaves `main` releasable. Each task
starts with a failing test. A stage is done when the test and lint commands
of `PROJECT.md` pass, with coverage at 100%. No stage adds a dependency.

| Stage | Result | Depends on | Version |
| :--- | :--- | :--- | :--- |
| 1 | No write can leave `--out` | none | 0.5.1 |
| 2 | `zotero` keeps entries of another source | 1 | 0.5.2 |
| 3 | A PDF downloader for two fixed hosts | 1 | 0.5.3 |
| 4 | Entries matched, metadata merged | none | 0.5.4 |
| 5 | The `bib` command | 2, 3, 4 | 0.6.0 |

Stages 2, 3 and 4 can be developed in parallel; the version numbers assume
that they merge in this order. Only 0.6.0 is released.

## Stage 1: close the containment gap

- `write.py`: add one check that a resolved path is inside resolved `--out`.
- `run.py`: use it in `pdf_destination` and for every other write.
- Tests: a `files/` symlink leaving `--out` refuses the run, and so does a
  lock that is a symlink leaving it; a symlinked `--out` itself still works.

## Stage 2: carry entries over between sources

No user-visible change until a `bib:` ID exists.

- Move `Plan` and rendering out of `run.py` (247 of 250 lines) to `plan.py`.
- New `carried.py`: read the existing bibliography, split entries by the
  owner in `citekeys.lock`, keep each other-owned entry's raw text and, for
  a `bib` run, the collection name table.
- `zotero` run: append carried entries; count their keys as live for
  `cg-renames` and their PDFs as referenced.
- Same paper in both: hand the key to a new Zotero item, else rename.
- Refuse when `bib:` IDs exist and the bibliography is unreadable.
- `check_bootstrap`: allow a lock without `zotero:` IDs; refuse a citekey
  that stands for two papers.
- Tests: carry-over is byte for byte; hand removal; takeover; rename;
  refusal; bib before Zotero, with and without `--bootstrap`; a Zotero-only
  directory gives the same output as before.
- Owner check: `scripts/check_zotero_data.py`.

## Stage 3: the PDF downloader

New package `sources/bib/`, not yet called by any command.

- `download.py`: one GET for both hosts. Checks scheme, host, port and user
  info on the URL and on every redirect; takes the allowed redirect hosts
  and headers from the caller; pacing, size, time and `%PDF-` checks;
  writes through a temporary file.
- `openalex_pdf.py`: work ID check, URL, `Authorization` header, no
  redirects, 6-second pacing, short and long 429, rejected key.
- `arxiv.py`: arXiv ID check, URL, 3-second pacing, stop on 403, and titles
  from arXiv's API.
- `pdf_lock.py`: parse and format `pdfs.lock`; skip a file whose hash
  matches.
- Tests, with fake transports: the security cases listed in the spec; the
  key is in no URL, message or arXiv request; the allowance running out is
  told apart from a short wait; an interrupted download leaves no file.

## Stage 4: matching and metadata

- First, record real OpenAlex responses as fixtures, to confirm `ids.arxiv`,
  `biblio` and `has_content` look as documented.
- `network/works.py`, `client.py`: read those fields; make the selected
  fields a client setting, so `network` cache keys do not change.
- `sources/bib/match.py`: the spec's own rule, using `raw_author_name`;
  refuse two entries for one work. Fixtures cover the trial's cases: a
  series as venue, `\_` in a DOI, `\&`, a two-year gap, a preprint twin
  and an arXiv link to another work.
- `sources/bib/latex.py`: the command allowlist, else `bibtex._escape`;
  length limits.
- `sources/bib/metadata.py`: merge bib and OpenAlex fields, render.
- `sources/bib/citekeys.py`: freeze safe keys, rename the rest.
- Tests: `network` requests and cache keys are unchanged; hostile `file`,
  LaTeX and `@comment` input; each field limit.
- Owner check: `scripts/benchmark_network.py`, one to two hours and about
  $0.6 of the daily allowance.

## Stage 5: the command

- `sources/bib/run.py`: match and plan everything, print the number and
  cost of downloads, download, then write. Carry Zotero entries and skip
  papers Zotero already has.
- PDF choice: OpenAlex, then arXiv. When the allowance is spent, write the
  entries that have a PDF and report the rest.
- `__main__.py`: `bib --bib --out --dry-run`, with an in-memory cache for
  the dry run. Move the commands apart to stay under 250 lines.
- Summary lines as in the spec.
- Tests, end to end with fake transports: fresh directory; second run
  downloads nothing; resume after a failure; allowance spent, then resumed;
  bib then Zotero and Zotero then bib; dry run writes nothing.
- Documentation: README with cost, daily limit and copyright of the PDFs;
  `PROJECT.md` output contract; glossary; two ADRs (two fixed hosts, mixed
  metadata); `docs/releases/v0.6.0.md`, which CI requires.

## Acceptance

Run by hand before stage 5 merges, on the 33-entry trial bibliography, which
is not committed. It costs about $0.20.

- 29 entries matched and about 16 PDFs, each opened and its title checked.
- Every other entry listed with a reason.
- A second run downloads nothing and changes no file.
- chitragupta reads the resulting `papers/`.

## Risks

| Risk | Response |
| :--- | :--- |
| OpenAlex changes its price or limits | The limits are constants in one module; arXiv still works |
| OpenAlex holds the wrong PDF for a work | 15 of 15 were right; no automatic check, and the README says so |
| Coverage is about half of a bibliography | Every omission is reported; the user can add the paper through Zotero |
| Prepaid OpenAlex credit is spent unnoticed | The cost is printed before downloading, and by `--dry-run` |
