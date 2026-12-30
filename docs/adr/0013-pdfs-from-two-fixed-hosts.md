# The BibTeX import downloads PDFs from OpenAlex and arXiv only

The user's own PDFs can come before both: see ADR-0015.

A `.bib` file has no PDFs, and an entry needs one (ADR-0005), so the `bib`
command downloads them. This amends ADR-0011's "import runs stay offline",
which still holds for `zotero`. Rules:

- Two hosts: OpenAlex's own copies at `content.openalex.org`, then arXiv.
  Every address is built from a checked ID. An address in the user's file or
  in an OpenAlex response is written for the reader and never fetched.
- OpenAlex may not redirect. arXiv may, between its own two hosts. Any other
  redirect is rejected.
- One download at a time, 10 seconds apart. A PDF is at most 100 MiB.
- `papers/pdfs.lock` records each PDF's source and SHA-256, so that a later
  run downloads nothing twice.
- When the day's OpenAlex allowance is spent, arXiv is not tried instead:
  which copy an entry gets must not depend on the day.

## Considered Options

- **Follow OpenAlex's `pdf_url` to publishers and repositories.** Rejected: any
  host could be named, including one on the user's own network.
- **ResearchGate and SSRN.** Rejected: neither offers programs access to PDFs.
- **arXiv only.** Rejected after a trial on 33 entries: 6 PDFs instead of 16.
- **An existing package** (`paperscraper`, `opencite`). Rejected: both found
  fewer PDFs in the same trial, and follow redirects to any host.

## Consequences

- About half of a bibliography gets no PDF; the summary lists each entry left
  out, with the reason.
- An OpenAlex PDF costs $0.01 of the free $1 a day.
- Nothing checks the title inside a PDF from OpenAlex. All 15 in the trial
  were right.
