# BibTeX files and Zotero share one papers directory, and Zotero wins

A run reads one source, `zotero` or `bib`, and updates the same `papers/`. The
item ID in `citekeys.lock` says which source owns an entry; a BibTeX file's
are `bib:<citekey in the file>`. A run carries the other source's entries over
unchanged. Rules:

- The same paper has one normalised title and shares a DOI, arXiv ID or PDF.
  Between Zotero and a BibTeX file, one title with the same authors and year
  is enough: Zotero items often lack a DOI.
  Zotero always wins: a `bib` run skips a paper Zotero gave, and a `zotero`
  run takes over the entry and its citekey.
- A citekey that another paper has gets a clash suffix.
- Of two entries for one paper in a file, the first is kept.
- A `bib` run never removes an entry, so several files can be fed in.

The user's own fields come first, because users correct them, and OpenAlex
fills the gaps. Both are third-party text that LaTeX will run, so only known
fields are copied, each up to a length limit, and a value with a command that
is not on a short list is written as plain text.

## Considered Options

- **A separate directory per source.** Rejected: chitragupta reads one.
- **Entries built from OpenAlex alone.** Rejected: safer, but it loses the
  user's corrections, and names the book series instead of the conference.
- **Limit only the length of a field.** Rejected: `\input{x}` is nine
  characters.
- **A title or a DOI alone makes the same paper.** Rejected: editions share a
  title, and chapters can carry their book's DOI.

## Consequences

- Papers with one title but other authors or another year, and no shared
  identifier, both stay; the summary names them.
- A conference paper and its journal version from one year, with one title and
  the same authors, count as one paper when Zotero has either.
- An entry leaves a `bib` import only when a person deletes it from
  `bibliography.bib`.
