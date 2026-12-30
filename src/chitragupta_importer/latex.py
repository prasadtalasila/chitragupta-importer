"""LaTeX in BibTeX values: reading it as plain text, and telling safe values from unsafe."""

import html
import re
import unicodedata

from chitragupta_importer.normalise import normal_title

_ACCENTS = {
    "`": "\u0300",
    "'": "\u0301",
    "^": "\u0302",
    "~": "\u0303",
    "=": "\u0304",
    "u": "\u0306",
    ".": "\u0307",
    '"': "\u0308",
    "r": "\u030a",
    "H": "\u030b",
    "v": "\u030c",
    "d": "\u0323",
    "c": "\u0327",
    "k": "\u0328",
    "b": "\u0331",
}
_LETTERS = {
    "ss": "ß",
    "o": "ø",
    "O": "Ø",
    "l": "ł",
    "L": "Ł",
    "ae": "æ",
    "AE": "Æ",
    "oe": "œ",
    "OE": "Œ",
    "aa": "å",
    "AA": "Å",
    "dh": "ð",
    "DH": "Ð",
    "th": "þ",
    "TH": "Þ",
    "dj": "đ",
    "DJ": "Đ",
    "ng": "ŋ",
    "NG": "Ŋ",
    "i": "i",
    "j": "j",
}
_SYMBOLS = {
    "textbackslash": "\\",
    "textbar": "|",
    "textless": "<",
    "textgreater": ">",
    "textasciitilde": "~",
    "textasciicircum": "^",
    "textbraceleft": "{",
    "textbraceright": "}",
}
_FORMATTING = "url emph textit textbf textsc texttt textsubscript textsuperscript".split()
_BASE = r"(?:\{\s*\\?([A-Za-z])\s*\}|\\([ij])(?![A-Za-z])|([A-Za-z]))"
_ACCENTED = re.compile(rf"\\([`'^~=.\"]\s*|[urHvdckb](?![A-Za-z])\s*){_BASE}")
_LETTER = re.compile(rf"\\({'|'.join(sorted(_LETTERS, key=len, reverse=True))})(?![A-Za-z])\s*")
_FORMAT_COMMAND = re.compile(rf"\\(?:{'|'.join(_FORMATTING)})(?![A-Za-z])\s*")
_SYMBOL = re.compile(rf"\\({'|'.join(_SYMBOLS)})(?![A-Za-z])\s*")
_ESCAPED = re.compile(r"\\([#$%&_{} ])")
_COMMAND = re.compile(r"\\([A-Za-z]+|.|$)", re.DOTALL)
_URL_ARGUMENT = re.compile(r"\\url\s*\{[^{}\\]*\}")
_ESCAPED_BRACE = re.compile(r"\\[{}]")
_BARE_AMPERSAND = re.compile(r"(?<!\\)&")
_COMMENT = re.compile(r"(?<!\\)%")
_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
_SAFE_COMMANDS = frozenset([*_ACCENTS, *_LETTERS, *_SYMBOLS, *_FORMATTING, *"#$%&_{} "])
# Stand-ins for escaped characters while grouping braces are removed.
_HELD = {"{": "\ue000", "}": "\ue001", "\\": "\ue002"}


def clean(value: str) -> str:
    """The value on one line, without control or other unprintable characters."""
    return "".join(c for c in " ".join(value.split()) if c.isprintable())


def _accented(match: re.Match) -> str:
    letter = match[2] or match[3] or match[4]
    return unicodedata.normalize("NFC", letter + _ACCENTS[match[1].strip()])


def _held(text: str) -> str:
    return _HELD.get(text, text)


def decode(value: str) -> str:
    """The value as plain text; a command this module does not know is left as written."""
    text = _ACCENTED.sub(_accented, value)
    text = _LETTER.sub(lambda m: _LETTERS[m[1]], text)
    text = _FORMAT_COMMAND.sub("", text)
    text = _SYMBOL.sub(lambda m: _held(_SYMBOLS[m[1]]), text)
    text = _ESCAPED.sub(lambda m: _held(m[1]), text)
    text = text.replace("{", "").replace("}", "")
    for char, stand_in in _HELD.items():
        text = text.replace(stand_in, char)
    return text


def title_key(title: str) -> str:
    """The title for comparison: decoded, `&` read as `and`, only letters and digits kept."""
    # Tags go last: this importer writes Zotero's `<i>` as `{\textless}i{\textgreater}`.
    plain = re.sub(r"\\[A-Za-z]+", " ", _TAG.sub("", html.unescape(decode(title))))
    return normal_title(unicodedata.normalize("NFC", plain.replace("&", " and ")))


def _balanced(value: str) -> bool:
    depth = 0
    for char in value:
        depth += {"{": 1, "}": -1}.get(char, 0)
        if depth < 0:
            return False
    return depth == 0


def escape_ampersands(value: str) -> str:
    """The value with each bare `&`, an error in LaTeX, as `\\&`; `\\url{...}` is left alone."""
    addresses = _URL_ARGUMENT.findall(value)
    texts = [_BARE_AMPERSAND.sub(r"\\&", text) for text in _URL_ARGUMENT.split(value)]
    return "".join(a + b for a, b in zip(texts, [*addresses, ""], strict=True))


def is_safe(value: str) -> bool:
    """Whether the braces pair up and every command only accents, escapes or formats text.

    TeX skips an escaped brace, BibTeX counts it and bibtexparser ignores it, so
    the braces must pair up both with and without the escaped ones. `^^` is
    refused since TeX reads `^^5c` as a backslash.
    """
    unescaped = _ESCAPED_BRACE.sub("", value)
    if "^^" in value or not _balanced(value) or not _balanced(unescaped):
        return False
    rest = _URL_ARGUMENT.sub("", value)
    return not _COMMENT.search(rest) and all(c in _SAFE_COMMANDS for c in _COMMAND.findall(rest))
