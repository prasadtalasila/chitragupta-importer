# Plan: a BibTeX file as a source

Implements `../specs/2026-12-29-bib-source-design.md`. Each stage is one
pull request. Each task starts with a failing test and ends with the test
and lint commands of `PROJECT.md` passing.

## Stage 1: close the containment gap (PATCH)

- `write.py`: add one check that a resolved path is inside resolved `--out`.
- `run.py`: use it in `pdf_destination` and for every other write.
- Test: a `files/` symlink leaving `--out` refuses the run.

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
  refusal; bib before Zotero, with and without `--bootstrap`; a Zotero-only directory gives the same output as before.

## Stage 3: the arXiv downloader

New package `sources/bib/`.

- `arxiv.py`: ID check, URL building, and titles from arXiv's API.
- `download.py`: host and scheme check on the URL and every redirect,
  3-second pacing, size, time and `%PDF-` checks, stop on 403.
- `arxiv_lock.py`: parse, format, skip a file whose hash matches.
- Tests: the security cases listed in the spec, with a fake transport.

## Stage 4: matching and metadata

- First, record a real OpenAlex response as a fixture, to confirm
  `ids.arxiv` and `biblio` look as documented.
- `network/works.py`, `client.py`: read those fields; make the selected
  fields a client setting, so `network` cache keys do not change.
- `sources/bib/match.py`: the spec's own rule, using `raw_author_name`;
  refuse two entries for one work. Fixtures cover the trial's cases: a
  series as venue, `\_` in a DOI, `\&`, a two-year gap, a preprint twin
  and an arXiv link to another work.
- `latex.py`: the command allowlist, else `bibtex._escape`; length limits.
- `sources/bib/metadata.py`: merge bib and OpenAlex fields, render.
- `sources/bib/citekeys.py`: freeze safe keys, rename the rest.

## Stage 5: the command (MINOR, 0.6.0)

- `sources/bib/run.py`: plan everything, then download and write; carry
  Zotero entries; skip papers Zotero already has.
- `__main__.py`: `bib --bib --out --dry-run`, with an in-memory cache for
  the dry run. Move the commands apart to stay under 250 lines.
- Summary lines as in the spec.
- README, `PROJECT.md` output contract, glossary, two ADRs, version 0.6.0
  and `docs/releases/v0.6.0.md`, which CI requires.

## Checks only the owner can run

`scripts/check_zotero_data.py` after stage 2, and
`scripts/benchmark_network.py` after stage 4, both against the private
library.
