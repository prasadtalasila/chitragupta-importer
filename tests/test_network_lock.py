"""Tests for the openalex.lock format."""

import pytest

from chitragupta_importer.network.lock import (
    carry_renames,
    format_openalex_lock,
    parse_openalex_lock,
)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a\tW1\nb W2\n", "line 2: expected <citekey><tab><OpenAlex ID>"),
        ("a\tW1\nb\tX2\n", "line 2: 'X2' is not an OpenAlex work ID"),
        ("a\tW1\n\na\tW2\n", "line 3: citekey 'a' is listed twice"),
        ("a\tW1\nb\tW1\n", "line 2: OpenAlex ID 'W1' is held by both 'a' and 'b'"),
    ],
)
def test_refusals(text, message):
    with pytest.raises(ValueError, match=f"^{message}$"):
        parse_openalex_lock(text)


def test_round_trip_sorted():
    lock = parse_openalex_lock("b\tW2\n\na\tW1\n")
    assert format_openalex_lock(lock) == "a\tW1\nb\tW2\n"


def test_duplicate_id_allowed_across_rename():
    assert parse_openalex_lock("a\tW1\nb\tW1\n", {"a": "b"}) == {"a": "W1", "b": "W1"}


def test_duplicate_id_allowed_across_rename_chain_in_either_order():
    renames = {"a": "b", "b": "c"}
    assert parse_openalex_lock("c\tW1\na\tW1\n", renames) == {"c": "W1", "a": "W1"}


def test_duplicate_id_refused_without_rename():
    with pytest.raises(ValueError, match="held by both"):
        parse_openalex_lock("a\tW1\nb\tW1\n", {"a": "c"})


def test_rename_cycle_does_not_loop():
    with pytest.raises(ValueError, match="held by both"):
        parse_openalex_lock("a\tW1\nz\tW1\n", {"a": "b", "b": "a"})


def test_carry_rename():
    lock = {"a": "W1"}
    assert carry_renames(lock, {"a": "b"}) == {"a": "W1", "b": "W1"}
    assert lock == {"a": "W1"}


def test_carry_rename_keeps_existing_line():
    assert carry_renames({"a": "W1", "b": "W2"}, {"a": "b"}) == {"a": "W1", "b": "W2"}


def test_carry_rename_follows_chain_to_last_successor():
    assert carry_renames({"a": "W1"}, {"a": "b", "b": "c"}) == {"a": "W1", "c": "W1"}


def test_carry_rename_survives_a_cycle():
    assert carry_renames({"a": "W1"}, {"a": "b", "b": "a"}) == {"a": "W1"}


@pytest.mark.parametrize(
    "renames", [{"a": "b", "b": "c"}, {"b": "c", "a": "b"}], ids=["forward", "reversed"]
)
def test_carry_rename_uses_nearest_predecessor_with_a_line(renames):
    carried = carry_renames({"a": "W1", "b": "W2"}, renames)
    assert carried == {"a": "W1", "b": "W2", "c": "W2"}
