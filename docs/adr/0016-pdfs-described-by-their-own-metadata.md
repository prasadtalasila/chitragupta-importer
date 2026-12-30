# A folder of PDFs is imported from what each file says about itself

Many PDFs have no reference manager record and no BibTeX entry, and are often
not scholarly. The `pdfs` command reads XMP metadata, then basic metadata, then
page 1, with PyMuPDF, and writes the entries straight into the bibliography. It
asks no network. It only adds: a PDF whose file, DOI, byline or title matches an
entry is skipped.

## Considered Options

- **GROBID.** Rejected: built for scholarly papers, and needs a server.
- **A language model.** Rejected by the user: the file's own fields suffice.
- **Look entries up in OpenAlex.** Rejected here: `bib` already does that.
- **Write a draft `.bib` to check first.** Rejected by the user: no
  intermediate step.
- **pypdfium2, pdf.js, Tika, Poppler.** Rejected: PyMuPDF gives metadata, XMP,
  text and font sizes in one package, and read 710 PDFs in under 3 seconds.
- **Add a different paper that has a taken title.** Rejected: a repeated paper
  is worse than a skipped one, which the summary lists.

## Consequences

- PyMuPDF is AGPL-3.0 or commercial, so it is an optional extra, imported only
  by this command.
- Entries can be wrong. The user corrects them; reruns keep the corrections.
- PDFs are untrusted: they are parsed in separate processes, so one that
  crashes the parser stops no other. One not read within the time limit has its
  process killed and is left out.
