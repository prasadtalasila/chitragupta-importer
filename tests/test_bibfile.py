"""Reading BibTeX text into plain entries and comments."""

from chitragupta_importer.bibfile import parse_bibtex


def test_field_names_are_lower_cased():
    parsed = parse_bibtex('@Article{Key, Title = {One {T}wo}, URL = "http://x.example/a_b"}')
    assert parsed.entries == [
        {"ID": "Key", "ENTRYTYPE": "article", "title": "One {T}wo", "url": "http://x.example/a_b"}
    ]


def test_strings_are_resolved_and_unknown_ones_kept():
    text = '@string{ieee = "IEEE Press"}\n@online{a, publisher = ieee, month = jan, year = 2020}'
    entry = parse_bibtex(text).entries[0]
    assert (entry["publisher"], entry["month"], entry["year"]) == ("IEEE Press", "jan", "2020")


def test_entries_sharing_a_citekey_are_all_kept_in_order():
    text = "@misc{a, title = {One}}\n@misc{a, title = {Two}}\n@misc{b, title = {Three}}"
    entries = parse_bibtex(text).entries
    assert [(e["ID"], e["title"]) for e in entries] == [("a", "One"), ("a", "Two"), ("b", "Three")]


def test_first_value_of_a_repeated_field_wins():
    entries = parse_bibtex("@misc{a, title = {One}, title = {Two}, year = {2020}}").entries
    assert entries == [{"ID": "a", "ENTRYTYPE": "misc", "title": "One", "year": "2020"}]


def test_broken_entry_does_not_hide_the_next_one():
    text = "@misc{bad, title = {never closed}\n@misc{b, title = {Two}}"
    assert [e["ID"] for e in parse_bibtex(text).entries] == ["b"]


def test_comments_keep_their_tabs():
    text = "@comment{cg-renames v1\nold\tnew\n}\nloose text\n@misc{a, title = {T}}"
    assert parse_bibtex(text).comments == ["cg-renames v1\nold\tnew"]
