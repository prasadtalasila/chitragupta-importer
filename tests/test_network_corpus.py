"""The citation corpus read from the bibliography."""

import hashlib

from chitragupta_importer.network.corpus import read_corpus

BIB = r"""@article{smith2020,
  title = {A {BERT} study of {\_}things},
  author = {van der Berg, Jan and Lee, A},
  year = {2020},
  journal = {Nature},
  doi = {https://doi.org/10.1000/ABC},
}

@inproceedings{lee2021,
  title = {Other},
  author = {Lee, A},
  year = {2021},
  booktitle = {ICML},
}
"""


def test_reads_fields_and_hash():
    corpus = read_corpus(BIB)
    second, first = corpus.papers
    assert corpus.sha256 == hashlib.sha256(BIB.encode("utf-8")).hexdigest()
    assert first.citekey == "smith2020"
    assert first.doi == "10.1000/abc"
    assert first.title == r"A {BERT} study of {\_}things"
    assert first.first_surname == "berg"
    assert first.year == 2020
    assert first.venue == "Nature"
    assert first.missing == ()
    assert second.venue == "ICML"
    assert second.missing == ("doi",)


def test_doi_from_url_when_field_empty():
    paper = read_corpus("@misc{a,\n  url = {https://doi.org/10.5/xyz},\n}\n").papers[0]
    assert paper.doi == "10.5/xyz"
    other = read_corpus("@misc{b,\n  url = {https://example.org/x},\n}\n").papers[0]
    assert other.doi == ""
    assert other.missing == ("doi", "title", "author", "year", "venue")


def test_arxiv_id_from_url_and_note():
    pdf = "@misc{a,\n  url = {https://arxiv.org/pdf/2305.18290v2},\n}\n"
    assert read_corpus(pdf).papers[0].arxiv == "2305.18290"
    note = "@misc{b,\n  note = {arXiv:2305.18290},\n}\n"
    assert read_corpus(note).papers[0].arxiv == "2305.18290"
    eprint = "@misc{c,\n  eprint = {https://arxiv.org/abs/1706.03762v1},\n}\n"
    assert read_corpus(eprint).papers[0].arxiv == "1706.03762"
    assert read_corpus("@misc{d,\n  title = {T},\n}\n").papers[0].arxiv == ""


def test_year_in_press_is_none_and_missing():
    paper = read_corpus("@misc{a,\n  year = {in press},\n}\n").papers[0]
    assert paper.year is None
    assert "year" in paper.missing


def test_reads_renames_block():
    text = BIB + "\n@comment{cg-renames v1\nold1\tsmith2020\nold2\tlee2021\nstray\n}\n"
    text += "@comment{something else}\n"
    assert read_corpus(text).renames == {"old1": "smith2020", "old2": "lee2021"}
    assert not read_corpus(BIB).renames


def test_surname_forms():
    def surname(author):
        return read_corpus("@misc{a,\n  author = {%s},\n}\n" % author).papers[0].first_surname

    assert surname("van der Berg, Jan and Lee, A") == "berg"
    assert surname("Jan van der Berg") == "berg"
    assert surname("{Van Der Berg}, Jan") == "berg"
    assert surname("") == ""
