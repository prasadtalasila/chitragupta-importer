"""LaTeX values read as plain text, and the allowlist that keeps macros out."""

import pytest

from chitragupta_importer.latex import clean, decode, is_safe, title_key


@pytest.mark.parametrize(
    ("value", "plain"),
    [
        (r"G{\"o}del", "Gödel"),
        (r"Cl{\'a}udio", "Cláudio"),
        (r"Cl\'{a}udio and Cl\'audio", "Cláudio and Cláudio"),
        (r"H{\o}gh", "Høgh"),
        (r"H\o gh", "Høgh"),
        (r"Fran\c{c}ois, Fran\c cois", "François, François"),
        (r"\v{S}koda and na\"{\i}ve", "Škoda and naïve"),
        (r"\AA rhus {\ss}", "Århus ß"),
        (r"R\&D 100\% a\_b", "R&D 100% a_b"),
        (r"\{x\} {\textbackslash}", "{x} \\"),
        (r"\emph{very} \textbf{bold}", "very bold"),
        (r"\url{http://a.b/c}", "http://a.b/c"),
        (r"\input{x}", r"\inputx"),
        ("{Digital {T}wins}", "Digital Twins"),
    ],
)
def test_decode(value, plain):
    assert decode(value) == plain


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (r"Composability {\&} Flexibility", "Composability and Flexibility"),
        ("Event-{B}", "event b"),
        (r"G{\"o}del", "Go\u0308del"),
        ("H<sub>2</sub>O &amp; more", "H2O and more"),
        (r"The \LaTeX way", "The way"),
    ],
)
def test_title_key_agrees(a, b):
    assert title_key(a) == title_key(b) != ""


@pytest.mark.parametrize(
    "value",
    [
        "plain",
        r"G{\"o}del \& Co",
        r"\textit{x} \textsuperscript{2}",
        r"\url{http://a.b/c%20d}",
        r"100\%",
        r"$x_1^2$",
        r"{\textbackslash}",
        r"\{a\}",
    ],
)
def test_safe_values(value):
    assert is_safe(value)


@pytest.mark.parametrize(
    "value",
    [
        r"\input{/etc/passwd}",
        r"\write18{rm -rf x}",
        r"\def\x{y}",
        r"\csname input\endcsname",
        "^^5cinput{x}",
        r"\url{^^5cinput}",
        r"\url{\input{x}}",
        "a } b {",
        "{a",
        "50% off",
        r"line \\ break",
        "ends \\",
        r"\@@input x",
    ],
)
def test_unsafe_values(value):
    assert not is_safe(value)


def test_clean_joins_lines_and_drops_control_characters():
    assert clean("a\n\t b\x00\u2028c\u200bd ") == "a b cd"


@pytest.mark.parametrize("value", [r"a \{", r"a \} b \{", r"a \{}", r"{\}"])
def test_braces_pair_up_with_and_without_the_escaped_ones(value):
    assert not is_safe(value)
    assert is_safe(r"a \{b\} {c}")
