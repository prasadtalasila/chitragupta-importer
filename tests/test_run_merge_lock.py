"""A URL tie merged by a bootstrap stays merged in every later import run."""

import pytest
from run_fixture import OSTRANDER, SMITH, build, snapshot

from chitragupta_importer.duplicates import parse_merge_lock
from chitragupta_importer.run import DuplicatesFound, ImportRefused, import_zotero

URL = "https://example.org/twins"
PAPER = {**OSTRANDER, "fields": {"title": "Twins, part one", "date": "2024", "url": URL}}
REPORT = {
    **SMITH,
    "item_type": "report",
    "fields": {"title": "Twins deliverable", "date": "2024", "url": URL},
}
MERGED = {"zotero:user/BBBB2222": "zotero:user/AAAA1111"}


@pytest.fixture(name="out")
def bootstrapped(tmp_path):
    """A papers directory whose bootstrap merged the report into the paper."""
    bib = tmp_path / "references.bib"
    bib.write_text(f"@article{{tw,\n  title = {{Twins}},\n  url = {{{URL}}},\n}}\n")
    out = tmp_path / "out"
    import_zotero(build(tmp_path / "v1", PAPER, REPORT), out, bib, merge_duplicates=True)
    return out


def test_later_run_keeps_the_merge(tmp_path, out):
    before = snapshot(out)
    summary = import_zotero(tmp_path / "v1" / "zotero", out, merge_duplicates=True)
    assert summary.duplicates == MERGED
    assert not summary.new_citekeys
    assert snapshot(out) == before


def test_merge_lock_names_the_group(out):
    text = (out / "merges.lock").read_text(encoding="utf-8")
    assert text == "zotero:user/AAAA1111\tzotero:user/BBBB2222\n"


def test_later_run_without_the_flag_lists_the_group(tmp_path, out):
    before = snapshot(out)
    with pytest.raises(DuplicatesFound, match="Twins deliverable"):
        import_zotero(tmp_path / "v1" / "zotero", out)
    assert snapshot(out) == before


def test_item_gone_from_the_library_leaves_no_group(tmp_path, out):
    summary = import_zotero(build(tmp_path / "v2", PAPER), out)
    assert summary.included == 1 and not summary.duplicates
    assert (
        import_zotero(tmp_path / "v1" / "zotero", out, merge_duplicates=True).duplicates == MERGED
    )


def test_deleting_the_merge_lock_undoes_the_merge(tmp_path, out):
    (out / "merges.lock").unlink()
    summary = import_zotero(tmp_path / "v1" / "zotero", out, merge_duplicates=True)
    assert summary.included == 2 and not (out / "merges.lock").exists()


def test_malformed_merge_lock_refused(tmp_path, out):
    (out / "merges.lock").write_text("zotero:user/AAAA1111\n", encoding="utf-8")
    with pytest.raises(ImportRefused, match="merges.lock: malformed lock file"):
        import_zotero(tmp_path / "v1" / "zotero", out, merge_duplicates=True)


def test_blank_lines_are_skipped():
    assert parse_merge_lock("\nb\ta\n\n") == {frozenset({"a", "b"})}
