"""Failures found in review: interrupted runs, hostile values and missed clashes."""

import pymupdf
import pytest
from pdf_fixture import write_pdf

from chitragupta_importer.bibfile import parse_bibtex
from chitragupta_importer.plan import WriteFailed
from chitragupta_importer.sources.bib import papers as papers_module
from chitragupta_importer.sources.pdf.fields import authors, describe
from chitragupta_importer.sources.pdf.run import import_pdfs
from chitragupta_importer.sources.pdf.xmp import xmp_fields


@pytest.fixture(name="dirs")
def _dirs(tmp_path):
    (tmp_path / "in").mkdir()
    return tmp_path / "in", tmp_path / "papers"


def _entries(out):
    return {e["ID"]: e for e in parse_bibtex((out / "bibliography.bib").read_text()).entries}


def test_a_rerun_restores_the_lock_line_a_failed_write_lost(dirs, monkeypatch):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", title="Fog")
    real = papers_module.atomic_write

    def fail_on_lock(path, text):
        if path.name == "citekeys.lock":
            raise OSError(28, "No space left on device", str(path))
        real(path, text)

    monkeypatch.setattr(papers_module, "atomic_write", fail_on_lock)
    with pytest.raises(WriteFailed):
        import_pdfs(pdfs, out)
    monkeypatch.undo()

    assert not import_pdfs(pdfs, out).added
    lock = (out / "citekeys.lock").read_text()
    assert lock == "bib:noauthor_fog_nodate\tnoauthor_fog_nodate\n"


@pytest.mark.parametrize("doi", ["10.1000/x^^5cinput^^7b/etc/passwd^^7d"])
def test_a_doi_that_tex_would_read_as_a_command_is_dropped(tmp_path, doi):
    path = write_pdf(tmp_path / "a.pdf", "Fog", f"doi:{doi}")
    assert "doi" not in describe(path).fields


@pytest.mark.parametrize(
    "existing, made, reason",
    [
        ("url = {https://doi.org/10.1000/ORIG}", {"small": "doi:10.1000/orig"}, "same DOI"),
        ("eprint = {2001.00001}", {"small": "doi:10.48550/arXiv.2001.00001"}, "same arXiv ID"),
    ],
)
def test_a_clash_shows_in_the_url_or_arxiv_id(dirs, existing, made, reason):
    pdfs, out = dirs
    out.mkdir()
    (out / "bibliography.bib").write_text(f"@misc{{mine,\n  title = {{A}},\n  {existing}\n}}\n")
    write_pdf(pdfs / "a.pdf", title="Other", **made)

    assert import_pdfs(pdfs, out).skipped == [("a.pdf", f"{reason} as mine")]


def test_the_pdf_a_hand_made_entry_names_is_known(dirs):
    pdfs, out = dirs
    (out / "files").mkdir(parents=True)
    write_pdf(pdfs / "a.pdf", title="Other")
    (out / "files" / "Some Paper.pdf").write_bytes((pdfs / "a.pdf").read_bytes())
    named = "file = {PDF:files/Some Paper.pdf:application/pdf;x:../../in/a.pdf:x}"
    (out / "bibliography.bib").write_text(f"@misc{{mine,\n  title = {{A}},\n  {named}\n}}\n")

    assert import_pdfs(pdfs, out).skipped == [("a.pdf", "same PDF as mine")]


def test_a_lock_record_without_its_entry_hides_no_pdf(dirs):
    pdfs, out = dirs
    write_pdf(pdfs / "a.pdf", title="Fog")
    import_pdfs(pdfs, out)
    (out / "bibliography.bib").write_text("@misc{noauthor_fog_nodate,\n  title = {Else}\n}\n")
    write_pdf(out / "files" / "noauthor_fog_nodate.pdf", "A different paper")

    assert [name for name, _ in import_pdfs(pdfs, out).added] == ["a.pdf"]


def test_a_dangling_link_in_files_takes_its_name_and_nothing_else(dirs, tmp_path):
    pdfs, out = dirs
    (out / "files").mkdir(parents=True)
    (out / "files" / "noauthor_fog_nodate.pdf").symlink_to(tmp_path / "nowhere")
    write_pdf(pdfs / "a.pdf", title="Fog")

    assert import_pdfs(pdfs, out).added == [("a.pdf", "noauthor_fog_nodate-1")]


def test_a_very_long_author_list_is_cut_at_a_name(dirs):
    pdfs, out = dirs
    names = "; ".join(f"Person Number{n}" for n in range(200))
    write_pdf(pdfs / "a.pdf", title="Fog", author=names)

    import_pdfs(pdfs, out)

    (entry,) = _entries(out).values()
    assert entry["author"].startswith("Person Number0 and ")
    assert entry["author"].endswith(" and others") and len(entry["author"]) <= 2_000


def test_an_initials_list_is_paired_into_names():
    assert authors("Smith, J., Jones, K.") == "Smith, J. and Jones, K."
    assert authors("Smith, J., Jones") == "Smith and J. and Jones"


def test_a_windows_login_is_not_an_author(tmp_path):
    path = write_pdf(tmp_path / "a.pdf", title="Fog", author="CORP\\jsmith")
    assert "author" not in describe(path).fields


@pytest.mark.parametrize("title", ["Programming ASP.NET", "Version 2.0 Plans"])
def test_a_title_that_only_looks_like_a_file_name_is_kept(tmp_path, title):
    assert describe(write_pdf(tmp_path / "a.pdf", title=title)).fields["title"] == title


def test_sideways_text_is_not_the_title(tmp_path):
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((30, 600), "arXiv:1706.03762v5 stamp", fontsize=30, rotate=90)
        page.insert_text((80, 60), "Real Heading", fontsize=18)
        doc.save(tmp_path / "a.pdf")

    assert describe(tmp_path / "a.pdf").fields["title"] == "Real Heading"


def test_each_xmp_property_is_read_once():
    nested = '<a xmlns:d="http://purl.org/dc/elements/1.1/">' + "<d:title>" * 20_000
    assert not xmp_fields(nested + "</d:title>" * 20_000 + "</a>")


@pytest.mark.parametrize("name", ["files/" + "x" * 300 + ".pdf", "files/a\x00.pdf"])
def test_a_file_field_that_is_no_path_stops_no_run(dirs, name):
    pdfs, out = dirs
    out.mkdir()
    (out / "bibliography.bib").write_text(f"@misc{{mine,\n  file = {{{name}}}\n}}\n")
    write_pdf(pdfs / "a.pdf", title="Fog")

    assert [made for made, _ in import_pdfs(pdfs, out).added] == ["a.pdf"]


def test_an_empty_xmp_property_hides_no_later_one():
    xml = '<a xmlns:d="http://purl.org/dc/elements/1.1/"><d:title/><d:title>Real</d:title></a>'
    assert xmp_fields(xml) == {"title": ["Real"]}


def test_latex_accents_do_not_make_an_author_junk(tmp_path):
    path = write_pdf(tmp_path / "a.pdf", title="Fog", author='J\\"org M\\"uller; Ada Lovelace')
    assert describe(path).fields["author"] == 'J"org M"uller and Ada Lovelace'
