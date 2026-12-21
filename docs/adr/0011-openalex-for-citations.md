# Citations come from OpenAlex, in a separate command that goes online

Zotero stores no citations, and only a scholarly index knows which papers cite
a given paper. A separate `network` command reads `papers/bibliography.bib`
and asks OpenAlex, which is free with an API key (required since 13 February
2026). Import runs stay offline. This amends ADR-0003, which rejected calling
an API: that still holds for reading the library, and the network command reads
only the importer's own output. Rules:

- The key comes from `OPENALEX_API_KEY` and is never written anywhere.
- Only DOIs, titles, first-author surnames, years, venues and OpenAlex IDs
  are sent. A contact email is sent only with `--mailto`.
- One request at a time, at most one per second. HTTP 429, 5xx, timeouts
  and connection errors are retried up to 5 times, honouring `Retry-After`
  and otherwise backing off exponentially; any other 4xx fails at once.
- Responses are cached in `papers/.openalex-cache/`: a work's own record and
  its references for 180 days, a work OpenAlex does not have for 7 days,
  citing lists and searches for 30 days.
  `--refresh` ignores the cache.
- A failed run writes neither the network nor `openalex.lock`, but keeps the
  cache, so a rerun after the daily budget resets resumes where it stopped.

## Considered Options

- **A `--network` option on the import run.** Rejected: every such import
  run would need the web, take minutes, and fail when OpenAlex does.
- **A local copy of the OpenAlex snapshot.** Rejected: hundreds of GB to keep
  current for about 600 papers.
- **Semantic Scholar or OpenCitations.** Not chosen: OpenAlex gives
  references, citing works and citation counts from one free API with
  batch lookups by DOI.
- **No cache.** Rejected: every run, and each benchmark setting, would spend
  the daily budget again.

## Consequences

- The network depends on OpenAlex's data on the day it was fetched, so two
  builds weeks apart can differ.
- The cache is the one thing a failed run leaves behind.
