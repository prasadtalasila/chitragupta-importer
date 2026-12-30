"""A BibTeX run without a network: scripted OpenAlex works, PDFs and arXiv titles."""

from dataclasses import dataclass, field
from typing import Any

from download_fixture import PDF, downloader, reply
from network_fixture import FakeClock, json_response, make_client, work_json

from chitragupta_importer.network.transport import Response
from chitragupta_importer.network.works import BIB_SELECT, work_from_json
from chitragupta_importer.sources.bib.arxiv import ArxivPdfs
from chitragupta_importer.sources.bib.entries import bib_entry
from chitragupta_importer.sources.bib.finder import PdfFinder
from chitragupta_importer.sources.bib.local_pdf import PdfFolder
from chitragupta_importer.sources.bib.match import Match
from chitragupta_importer.sources.bib.openalex_pdf import OpenAlexPdfs
from chitragupta_importer.sources.bib.run import Tools, import_bib

NOT_FOUND = Response(404, {}, b"")


def fields(key="ada2020", entry_type="article", **values):
    """A parsed entry; its defaults agree with `openalex_work`."""
    base = {"title": "Twin Ships", "author": "Lovelace, Ada and Byron, Bob", "year": "2020"}
    merged = {"ID": key, "ENTRYTYPE": entry_type, **base, **values}
    return {name: value for name, value in merged.items() if value is not None}


def entry(key="ada2020", entry_type="article", **values):
    """The BibEntry of `fields`."""
    return bib_entry(fields(key, entry_type, **values))


def bibtex(key="ada2020", entry_type="article", **values):
    """The text of `fields` as the user would write it."""
    items = list(fields(key, entry_type, **values).items())[2:]
    body = "".join(f"  {name} = {{{value}}},\n" for name, value in items)
    return f"@{entry_type}{{{key},\n{body}}}\n"


def openalex_work(work_id="W1", *, pdf=True, arxiv="", **overrides):
    """OpenAlex JSON as the `bib` command asks for it."""
    names = ("Ada Lovelace", "Bob Byron")
    base = {
        "title": "Twin ships",
        "doi": f"https://doi.org/10.1000/{work_id.lower()}",
        "authorships": [{"raw_author_name": n, "author": {"display_name": n}} for n in names],
        "has_content": {"pdf": pdf},
        "ids": {"arxiv": f"https://arxiv.org/abs/{arxiv}"} if arxiv else {},
    }
    return work_json(work_id, **(base | overrides))


def match(entry_fields=None, arxiv="", **overrides):
    """A Match of `fields` with `openalex_work`; keyword arguments go to the work."""
    work = work_from_json(openalex_work(arxiv=arxiv, **overrides))
    return Match(entry(**(entry_fields or {})), work, work.arxiv)


def results(*works):
    """An OpenAlex search reply."""
    return json_response({"results": list(works)})


def feed(**titles):
    """An arXiv API reply; `x2305_07244="T"` names the paper 2305.07244."""
    entries = "".join(
        f"<entry><id>http://arxiv.org/abs/{name[1:].replace('_', '.')}v1</id>"
        f"<title>{title}</title></entry>"
        for name, title in titles.items()
    )
    return reply(f'<feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>'.encode())


def pdf(data=PDF):
    """A step that answers with a new PDF reply each time."""
    return lambda: reply(data)


@dataclass
class World:
    """The user's file, the papers directory and the scripted network of one test."""

    root: Any
    api: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)
    progress: list = field(default_factory=list)
    opener: Any = None
    client: Any = None
    pdf_dir: Any = None

    @property
    def out(self):
        """The papers directory."""
        return self.root / "papers"

    def tools(self, cache=None):
        """Tools over the scripted replies; the cache is outside the papers directory."""
        clock = FakeClock()
        self.client = make_client(
            cache or self.root / "cache", responses=self.api, clock=clock, select=BIB_SELECT
        )
        loader, self.opener = downloader(self.files, clock)
        finder = PdfFinder(OpenAlexPdfs(loader, "KEY"), ArxivPdfs(loader))
        folder = PdfFolder(self.pdf_dir, self.out) if self.pdf_dir else None
        return Tools(self.client, finder, self.progress.append, folder)

    def run(self, *entries, dry_run=False):
        """Import the entries, given as BibTeX text."""
        bib = self.root / "refs.bib"
        bib.write_text("\n".join(entries), encoding="utf-8")
        return import_bib(bib, self.out, self.tools(), dry_run=dry_run)

    def read(self, name="bibliography.bib"):
        """The text of a file of the papers directory."""
        return (self.out / name).read_text(encoding="utf-8")

    def tree(self):
        """Every file of the papers directory with its bytes."""
        paths = self.out.rglob("*") if self.out.exists() else ()
        return {str(p.relative_to(self.out)): p.read_bytes() for p in paths if p.is_file()}
