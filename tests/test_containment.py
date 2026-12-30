"""No write leaves --out, whatever symlinks it holds."""

import datetime

import pytest
from network_fixture import make_client
from run_fixture import OSTRANDER, build, snapshot

from chitragupta_importer.network.run import NetworkRefused, write_network
from chitragupta_importer.network.select import Bounds
from chitragupta_importer.run import ImportRefused, import_zotero
from chitragupta_importer.write import first_outside

LOCKS = ["bibliography.bib", "citekeys.lock", "collections.lock", "renames.lock", "merges.lock"]


def _outside(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    return elsewhere, out


def test_files_symlink_leaving_out_refused(tmp_path):
    elsewhere, out = _outside(tmp_path)
    (out / "files").symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(ImportRefused, match="files.*outside"):
        import_zotero(build(tmp_path, OSTRANDER), out)
    assert not snapshot(elsewhere)
    assert [p.name for p in out.iterdir()] == ["files"]


@pytest.mark.parametrize("name", LOCKS)
def test_symlinked_output_leaving_out_refused(tmp_path, name):
    elsewhere, out = _outside(tmp_path)
    (out / name).symlink_to(elsewhere / name)
    with pytest.raises(ImportRefused, match=f"{name}.*outside"):
        import_zotero(build(tmp_path, OSTRANDER), out)
    assert not snapshot(elsewhere)


def test_symlinked_out_itself_works(tmp_path):
    elsewhere, _ = _outside(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(elsewhere, target_is_directory=True)
    import_zotero(build(tmp_path, OSTRANDER), link)
    assert (elsewhere / "bibliography.bib").is_file()


@pytest.mark.parametrize("name", ["citation-network.gexf", "openalex.lock", ".openalex-cache"])
def test_network_output_leaving_out_refused(tmp_path, name):
    elsewhere, out = _outside(tmp_path)
    (out / "bibliography.bib").write_text("", encoding="utf-8")
    (out / name).symlink_to(elsewhere / name)
    client = make_client(tmp_path / "cache")
    with pytest.raises(NetworkRefused, match=f"{name}.*outside"):
        write_network(out, client, Bounds(), datetime.date(2026, 1, 1))


def test_first_outside_names_the_first_offender(tmp_path):
    assert first_outside(tmp_path, ["a", "files/b.pdf"]) is None
    assert first_outside(tmp_path, ["a", "../b", "../c"]) == tmp_path / "../b"
