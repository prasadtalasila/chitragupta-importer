# Project Instructions

Instructions specific to chitragupta-importer, for contributors and
coding agents alike. `AGENTS.md` holds the general coding guidelines;
this file holds what cannot be inferred from them.

## Autonomy

Work through the full cycle for routine changes without pausing at each
step. Pause only for irreversible actions (force-push, history rewrite,
deletion, publishing) or requirements with two defensible readings that
lead to materially different work.

## Behaviour

**Think before coding.** State assumptions. Where several readings
exist, present them rather than choosing silently.

**Simplicity first.** Write the minimum that solves the stated problem.
No speculative abstraction, unrequested configurability, or defensive
handling for impossible states.

**Surgical changes.** Every changed line traces to the task. Match local
style. Remove imports your change orphans; report pre-existing dead code
instead of deleting it in the same diff.

**Goal-driven execution.** Turn the task into a check you can run.
"Fix the bug" becomes "write a failing test, then make it pass."

## Build and test commands

The project is managed with [uv](https://docs.astral.sh/uv/).

| Task | Command |
| :--- | :--- |
| Install | `uv sync` |
| Test | `uv run pytest --cov --cov-report=term-missing` |
| Lint | `uv run ruff check . && uv run ruff format --check . && uv run pylint src tests` |
| Build | `uv build` |

## Verifying a change

Run the test and lint commands above. Line and branch coverage stays at
100%. Compare against the merge base before reporting a regression: run
the same command there and compare counts. Report pre-existing failures;
do not fix them in the same diff.

For a change to the key rule (`citekeys.key_stem`, `citekeys.export_stem`) or to the BibTeX
rendering (`bibtex.py`), also run the check against a real Zotero library
and the bibliography Zotero exported from it. It is a dry run and
writes nothing:

```bash
uv run python scripts/check_zotero_data.py --merge-duplicates ~/Zotero old.bib
```

It prints aggregate numbers only: the bootstrap counts, the key-rule match
rate and, per field, how many frozen entries differ from the existing
bibliography. Not run in CI, since the library is private; never commit
its output.

For a change to OpenAlex matching or to the bounds, also run the
benchmark, which makes three cold builds with `OPENALEX_API_KEY` set. They
take two to three hours, and up to about $1, the whole daily budget; run it
on a day without another cold build:

```bash
uv run python scripts/benchmark_network.py --merge-duplicates ~/Zotero
```

It prints one aggregate line per bound (50, 100, 200). Like the check
above it is private and not run in CI; never commit its output.

Claim something passes only after seeing it pass.

## Shipping

1. Branch from the default branch. Never commit to it directly.
1. Commit following the format below.
1. Sweep documentation your change made stale. Search the repository for
   paths, names and numbers you moved.
1. Open a pull request using `.github/pull_request_template.md`.
1. Address review, then merge.

## Commit messages

- **Title:** imperative mood, concise, describing the change's effect.
  Pull requests are squash-merged and the PR title becomes the commit
  title. Never add the PR number by hand; GitHub appends it.
- **Body:** a blank line, then bullets that each start with a
  present-tense verb (Fix, Add, Remove) and name a concrete change. No
  preamble. Lines wrap at 72 characters; continuation lines are indented
  two spaces.
- **No closing keywords** (`Closes #N`) in the commit; they belong in
  the PR description.

## Versioning

Semantic versioning, in `pyproject.toml`'s `[project].version`, bumped
by the most significant change in a release:

- **PATCH:** bug fixes, documentation, tests, CI.
- **MINOR:** new backward-compatible behaviour, such as a new source
  reference manager or a new optional CLI option.
- **MAJOR:** a change to the `papers/` output format, the
  `citekeys.lock` format, or an existing CLI option's shape.

## Releasing

Only major and minor versions are released; a patch version reaches PyPI
with the next one. A pull request that raises the major or minor version
also adds `docs/releases/v<version>.md`, written by the coding agent from
`.github/RELEASE_TEMPLATE.md` and the changes since the last release. CI
fails without it. Review the notes with the pull request: they are
published as they stand.

Merging it runs `.github/workflows/release.yml`, which tests and builds the
package, uploads it to PyPI, then creates the tag and the GitHub Release.
Never create either by hand. If a job fails, re-run the failed jobs. PyPI
never accepts the same version twice, so a faulty release needs a new
version.

The upload uses PyPI trusted publishing, so no token is stored. The PyPI
project must list this repository, the workflow `release.yml` and the
environment `pypi` as its trusted publisher.

## Code standards

ruff (`pyproject.toml`) and pylint (`.pylintrc`) enforce style. Run them
rather than reasoning about style. pylint also enforces the size limits
from `AGENTS.md`: at most 25 statements per function and 250 lines per
module. Add a dependency only when the task requires it.

## Output contract

The importer writes only inside the output `papers/` directory and
never writes to a reference manager's own files or the user's BibTeX file;
`zotero.sqlite` is opened read-only. A run is refused when a path it may write
resolves outside that directory. A citekey, once written to `papers/citekeys.lock`,
never moves to another paper. It changes spelling only once, when it is
longer than 30 characters: the old spelling stays reserved and the
rename is recorded in `papers/renames.lock` and the bibliography's
`cg-renames` block.

The `pdfs` command only adds entries and PDFs, asks no network, and records
its PDFs in `papers/pdfs.lock` as `bib` does.

The `zotero` and `bib` commands update the same directory: each keeps the
other's entries, and Zotero wins when both have a paper. The `bib`
command, and only it, downloads PDFs, from `content.openalex.org` and
arXiv alone. With `--pdf-dir` it also copies PDFs from that folder, and only
regular files directly inside it. It records both in `papers/pdfs.lock`. The `network`
command, and only it, writes `papers/citation-network.gexf` and
`papers/openalex.lock`. Both use `papers/.openalex-cache/`; a failed
`network` run leaves only the cache, a failed `bib` run also the PDFs it
has added and their lock. A `zotero` run records in
`papers/merges.lock` the duplicate groups that only its bootstrap could see.

The design is in
`docs/superpowers/specs/2026-11-13-zotero-importer-design.md`,
`docs/superpowers/specs/2026-11-24-citekey-renames-design.md`,
`docs/superpowers/specs/2026-12-21-citation-network-design.md`,
`docs/superpowers/specs/2026-12-29-bib-source-design.md` and
`docs/superpowers/specs/2026-12-30-pdf-folder-design.md`.
