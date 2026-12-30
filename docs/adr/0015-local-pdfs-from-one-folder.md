# The BibTeX import takes the user's own PDFs from one folder

Many entries have no PDF at OpenAlex or arXiv (ADR-0013), though the user often
has one. A `.bib` file may come from someone else, and its `file` field could name any
file on the computer, which would then be copied into `papers/`. So the user, not
the file, says where PDFs are. Rules:

- `--pdf-dir` names one folder. Without it the `file` field is ignored.
- The field gives the name of a regular file directly inside the folder. A path,
  a symlink and a name with a character that a shell or a path uses are refused.
- The folder and `--out` may not overlap.
- A local PDF is used before a download, and an entry that has one is kept even
  when OpenAlex does not know the paper.

## Considered Options

- **Follow the paths in the file.** Rejected: any PDF the user can read could be
  copied.
- **Allow subfolders, and check that the resolved path stays inside.** Rejected:
  Zotero's exports would work unchanged, but the rule is harder to check and to
  explain.
- **Require the name to be the citekey.** Rejected: the citekey comes from the
  same untrusted file, so it adds no safety, users would rename their PDFs, and
  some citekeys cannot be file names.

## Consequences

- A bibliography can still name any PDF in the folder, the wrong one included.
  The summary lists each for the user to check.
- PDFs exported by Zotero in `files/<n>/` must be moved into one folder first.
