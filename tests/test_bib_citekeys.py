"""Which citekey a BibTeX entry gets."""

import pytest
from bib_run_fixture import match

from chitragupta_importer.carried import ExistingEntry
from chitragupta_importer.sources.bib.citekeys import Citekeys, is_managed
from chitragupta_importer.sources.bib.pdf_lock import PdfRecord


def existing(tmp_path, citekey, owner="", **fields):
    """An entry of the bibliography; its title agrees with `match`."""
    values = {"title": "Twin Ships", **fields}
    return ExistingEntry(citekey, owner, "", values, tmp_path / f"{citekey}.pdf")


def place(lock, entries=(), pdfs=None, **entry_fields):
    """The placement of one match."""
    return Citekeys(lock, entries, pdfs or {}).place(match(entry_fields))


def test_new_entry_keeps_its_citekey():
    placed = place({})
    assert (placed.citekey, placed.lock, placed.known) == ("ada2020", {"bib:ada2020": "ada2020"}, 0)


@pytest.mark.parametrize("held", ["ada2020", "ADA2020"])
def test_another_papers_citekey_gives_the_newcomer_a_suffix(held):
    placed = place({"zotero:user/1": held})
    assert placed.citekey == "ada2020-1"
    assert placed.lock == {"bib:ada2020": "ada2020-1"}
    assert not placed.renames


def test_unusable_citekey_is_replaced_and_reserved():
    placed = place({}, key="Ada:2020/x")
    assert placed.citekey.startswith("lovelace")
    assert placed.renames == {"Ada:2020/x": placed.citekey}
    assert placed.lock["renamed:Ada:2020/x"] == "Ada:2020/x"


@pytest.mark.parametrize(
    "key", ["../../etc/x", "a\\b", "CON", "a" * 31, "a b", 'a"b', "a%b", "a^^5cb", "a$b"]
)
def test_dangerous_citekeys_never_become_a_file_name(key):
    citekey = place({}, key=key).citekey
    assert citekey == "lovelace_twin_2020"


def test_unprintable_citekey_is_neither_reserved_nor_stored():
    placed = place({}, key="a\tb")
    assert placed.lock == {f"bib:{placed.citekey}": placed.citekey}
    assert not placed.renames


def test_unusable_citekey_that_another_paper_holds_is_no_rename():
    long = "b" * 31
    assert not place({"renamed:x": long}, key=long).renames


def test_same_paper_by_doi_keeps_its_citekey(tmp_path):
    entries = [existing(tmp_path, "old", "bib:old", doi="10.1000/w1")]
    placed = place({"bib:old": "old"}, entries)
    assert (placed.citekey, placed.lock, placed.known) == ("old", {}, True)


def test_same_paper_by_the_source_of_its_pdf(tmp_path):
    entries = [existing(tmp_path, "old", "bib:old")]
    placed = place({"bib:old": "old"}, entries, {"old": PdfRecord("openalex:W1", "0")})
    assert placed.citekey == "old"


def test_entry_nobody_owns_is_claimed_by_the_same_paper(tmp_path):
    placed = place({}, [existing(tmp_path, "hand", doi="10.1000/w1")])
    assert (placed.citekey, placed.lock) == ("hand", {"bib:ada2020": "hand"})


def test_own_entry_with_a_corrected_title_is_the_same_paper(tmp_path):
    entries = [existing(tmp_path, "ada2020", "bib:ada2020", title="Twin Shps", doi="10.1000/w1")]
    assert place({"bib:ada2020": "ada2020"}, entries).known


def test_own_key_and_title_with_another_doi_is_another_paper(tmp_path):
    entries = [existing(tmp_path, "ada2020", "bib:ada2020", doi="10.1000/w9")]
    assert place({"bib:ada2020": "ada2020"}, entries).citekey == "ada2020-1"


def test_two_spellings_of_one_file_name_are_kept_apart():
    assert place({"bib:x": "caf\u00e9"}, key="cafe\u0301").citekey == "cafe\u0301-1"


def test_own_key_reused_for_another_paper_gets_a_suffix(tmp_path):
    entries = [existing(tmp_path, "ada2020", "bib:ada2020", title="Older")]
    placed = place({"bib:ada2020": "ada2020"}, entries)
    assert (placed.citekey, placed.lock) == ("ada2020-1", {"bib:ada2020-1": "ada2020-1"})


def test_owner_of_a_later_newcomer_is_still_unused(tmp_path):
    lock = {"bib:ada2020": "ada2020", "bib:ada2020-1": "elsewhere"}
    placed = place(lock, [existing(tmp_path, "ada2020", "bib:ada2020", title="Older")])
    assert placed.lock == {"bib:ada2020-1+": "ada2020-1"}


@pytest.mark.parametrize(("source", "citekey"), [("openalex:W1", "a"), ("openalex:W2", "ada2020")])
def test_entry_removed_by_hand_is_known_by_its_pdf_record(source, citekey):
    assert place({"bib:ada2020": "a"}, (), {"a": PdfRecord(source, "0")}).citekey == citekey


def test_entry_removed_by_hand_without_a_pdf_record_is_new():
    assert place({"bib:ada2020": "a"}).citekey == "ada2020"


def test_same_title_names_only_managed_entries(tmp_path):
    owned = existing(tmp_path, "z", "zotero:user/1")
    entries = [owned, existing(tmp_path, "b", "bib:b"), existing(tmp_path, "h")]
    assert Citekeys({}, entries, {}).same_title(match()) == ["z"]
    assert [is_managed(e) for e in entries] == [True, False, False]
