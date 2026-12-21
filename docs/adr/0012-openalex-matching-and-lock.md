# Corpus papers match OpenAlex by DOI, then by agreeing metadata, and the match is frozen

Each corpus paper is matched to one OpenAlex work: by a line in
`papers/openalex.lock` first, then by its DOI, then by its arXiv ID (both free
single-work fetches, accepted only if the title agrees), then, as the one paid
step, by a title search whose
candidate must agree on the normalised title, the first author's surname,
the year (one apart allowed, for preprints) and, when both sides have one,
the venue, judged by word overlap once filler words such as "proceedings"
and "ieee" are dropped, since Zotero and OpenAlex name venues differently. Exactly one agreeing candidate is a match; anything else leaves the
paper unmatched, with a reason, the empty fields and, if ambiguous, up to
three candidates. A new match is written to the private `openalex.lock`
(`<citekey><TAB><OpenAlex ID>`), so a paper's identity does not change between
runs. A lock line always beats a new match for the same work. The owner can
pin or correct a match by editing that file. A rename in the bibliography's
`cg-renames` block carries its line to the new citekey. When OpenAlex merges a
locked work into another, the line follows it to the canonical ID: the paper
is unchanged, only its OpenAlex name.

## Considered Options

- **Match on every run, with no lock.** Rejected: an OpenAlex change could
  silently move a paper to another work, and the network would shift under
  the owner.
- **Accept the best-scoring candidate.** Rejected: a wrong match puts false
  edges into the network, which is worse than a reported gap.
- **Pin matches in Zotero's `extra` field.** Rejected: the importer never
  writes to a reference manager's files (ADR-0003).

## Consequences

- Unmatched papers are in the network as `matched=false` nodes with no edges
  until the owner adds a DOI in Zotero or pins an ID.
- `openalex.lock` lines for citekeys no longer in the bibliography are kept,
  since a dormant item may return.
