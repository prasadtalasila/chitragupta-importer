"""A papers directory that already holds entries from a BibTeX file."""

ENTRY = """@article{refs2024,
\ttitle = {Calibrating the {Digital} {T}win},
\tdoi = {10.1/cal},
\tauthor = {Ostrander, Ingrid},
\tfile = {Full Text PDF:files/refs2024.pdf:application/pdf},
}
"""
OTHER = """@misc{Other&20,
  title = {Something {\\"e}lse},
  note = "hand  edited",
}
"""


def write_papers(out, *entries, lock=None, pdfs=()):
    """Write `entries` as the bibliography, with a `bib:` lock line for each citekey."""
    (out / "files").mkdir(parents=True)
    (out / "bibliography.bib").write_text("\n".join(entries), encoding="utf-8")
    keys = [text.split("{", 1)[1].split(",", 1)[0] for text in entries]
    lines = [f"bib:{key}\t{key}\n" for key in keys] if lock is None else lock
    (out / "citekeys.lock").write_text("".join(lines), encoding="utf-8")
    for name, data in pdfs:
        (out / "files" / name).write_bytes(data)


def read(out, name):
    """The text of one file of the papers directory."""
    return (out / name).read_text(encoding="utf-8")
