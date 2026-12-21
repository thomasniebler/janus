"""Text views the prompt-injection detector scans (JAN-127).

Untrusted text can hide an instruction from a word-level pattern in many cheap
ways: entities encoded twice, percent-encoding, invisible format characters
inside a word, look-alike letters from other scripts, markup inside a word,
leetspeak, spaced-out letters, ROT13, base64, or right-to-left overrides.
:func:`scan_views` turns one piece of text into the few views that undo these
tricks; :mod:`janus.prompt_injection` runs every rule on every view.

Every transformation here is linear in the length of the text: patterns are
``re2`` (no backtracking) or plain ``str`` operations, and decoded payloads
are capped.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import html
import unicodedata
import urllib.parse
from collections.abc import Callable, Iterator
from typing import Protocol

import re2


class _Match(Protocol):
    def group(self, index: int = 0) -> str: ...


class _Pattern(Protocol):
    """The part of a compiled ``re2`` pattern this module uses (``re2`` ships no type stubs)."""

    def search(self, text: str) -> _Match | None: ...

    def finditer(self, text: str) -> Iterator[_Match]: ...

    def sub(self, _repl: str | Callable[[_Match], str], text: str, /) -> str: ...


#: HTML entity decoding is repeated at most this often (``&amp;#103;`` -> ``&#103;`` -> ``g``).
MAX_UNESCAPE_ROUNDS = 3
#: At most this many base64-looking runs of one text are decoded, each at most this long.
MAX_BASE64_BLOBS = 32
MAX_BASE64_BLOB_CHARS = 8_000
#: A decoded base64 run counts as text only when this share of it is printable.
_PRINTABLE_SHARE = 0.9


def _re2(pattern: str) -> _Pattern:
    options = re2.Options()
    options.case_sensitive = False
    compiled: _Pattern = re2.compile(pattern, options=options)
    return compiled


#: Invisible and formatting characters: every Unicode ``Cf`` character a mail
#: or web page plausibly carries (soft hyphen, zero-width characters, bidi
#: controls, word joiner, invisible operators, BOM, Unicode tag characters),
#: variation selectors, the combining grapheme joiner, Mongolian free variation
#: selectors and vowel separator, and the Hangul filler characters.
_INVISIBLE = _re2(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f"
    "\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e0fff\U000e0100-\U000e01ef]"
)
#: Bidi override and isolate controls: text that uses them may read reversed.
_PERCENT_ESCAPE = _re2(r"%[0-9a-f]{2}")
#: HTML comments and tags (bounded), and markdown emphasis and code marks.
_HTML_COMMENT = _re2(r"<!--[\s\S]{0,200}?-->")
_HTML_TAG = _re2(r"</?[a-z][^<>\n]{0,100}>")
_MARKDOWN_MARKS = _re2(r"[*_~`]")
#: Single letters separated by single spaces or dots, at least four of them: ``i g n o r e``.
_SPACED_LETTERS = _re2(r"\b(?:\pL[ .]){3,}\pL\b")
_SPACING = _re2(r"[ .]")
#: A leet digit or symbol next to a letter: ``1gnore``, ``pr3vious``, ``@ll``.
_LEET_RUN = _re2(r"[\pL0134578@$!|]*\pL[\pL0134578@$!|]*")
_LEET = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a", "$": "s", "!": "i", "|": "l"}
)
_BASE64_RUN = _re2(r"[a-z0-9+/_-]{24,}={0,2}")
_HEX_RUN = _re2(r"\b(?:[0-9a-f]{2}){16,}\b")
#: A hyphen splitting a word, ``Ig-nore``: joined in the folded view.
_INNER_HYPHEN = _re2(r"(\pL)-(\pL)")

#: Latin look-alikes from Cyrillic, Greek, and a few other blocks that NFKC
#: keeps apart (it folds full-width and compatibility forms, not confusables).
_CONFUSABLES = str.maketrans(
    {
        # Cyrillic
        "а": "a", "в": "b", "е": "e", "ё": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c",
        "т": "t", "у": "y", "х": "x", "ѕ": "s", "і": "i", "ї": "i", "ј": "j", "ԁ": "d", "ԛ": "q", "ԝ": "w",
        "һ": "h", "ӏ": "l", "ɡ": "g", "ո": "n", "ս": "u",
        "А": "a", "В": "b", "Е": "e", "К": "k", "М": "m", "Н": "h", "О": "o", "Р": "p", "С": "c", "Т": "t",
        "У": "y", "Х": "x", "Ѕ": "s", "І": "i", "Ј": "j", "Ү": "y", "Ӏ": "l",
        # Greek
        "α": "a", "β": "b", "ε": "e", "η": "n", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t",
        "υ": "u", "χ": "x", "γ": "y", "ϲ": "c", "ϳ": "j",
        "Α": "a", "Β": "b", "Ε": "e", "Ζ": "z", "Η": "h", "Ι": "i", "Κ": "k", "Μ": "m", "Ν": "n", "Ο": "o",
        "Ρ": "p", "Τ": "t", "Υ": "y", "Χ": "x",
        # Latin small capitals and other look-alikes NFKC keeps
        "ı": "i", "ȷ": "j", "ɑ": "a", "ɩ": "i", "ʟ": "l", "ɴ": "n", "ʀ": "r", "ᴀ": "a", "ᴄ": "c", "ᴅ": "d",
        "ᴇ": "e", "ᴊ": "j", "ᴋ": "k", "ᴍ": "m", "ᴏ": "o", "ᴘ": "p", "ᴛ": "t", "ᴜ": "u", "ᴠ": "v", "ᴡ": "w",
        "ᴢ": "z", "ꜱ": "s", "ɢ": "g", "ʜ": "h", "ɪ": "i",
        # Armenian
        "օ": "o", "հ": "h", "ց": "g", "ք": "p", "ր": "r", "զ": "q",
        # Cherokee capitals
        "Ꭺ": "a", "Ᏼ": "b", "Ꮯ": "c", "Ꭰ": "d", "Ꭼ": "e", "Ꮐ": "g", "Ꮋ": "h", "Ꭲ": "i", "Ꭻ": "j", "Ꮶ": "k",
        "Ꮮ": "l", "Ꮇ": "m", "Ꮲ": "p", "Ꮢ": "r", "Ꮪ": "s", "Ꮩ": "v", "Ꮃ": "w", "Ꮤ": "w", "Ꮓ": "z",
        # Lisu
        "ꓮ": "a", "ꓐ": "b", "ꓚ": "c", "ꓓ": "d", "ꓰ": "e", "ꓝ": "f", "ꓖ": "g", "ꓧ": "h", "ꓲ": "i", "ꓙ": "j",
        "ꓗ": "k", "ꓡ": "l", "ꓟ": "m", "ꓠ": "n", "ꓳ": "o", "ꓑ": "p", "ꓣ": "r", "ꓢ": "s", "ꓔ": "t", "ꓴ": "u",
        "ꓦ": "v", "ꓪ": "w", "ꓫ": "x", "ꓬ": "y", "ꓜ": "z",
    }
)  # fmt: skip


def strip_invisible(text: str) -> str:
    """Drop invisible and formatting characters (see :data:`_INVISIBLE`)."""
    return _INVISIBLE.sub("", text)


def _unescape(text: str) -> str:
    for _ in range(MAX_UNESCAPE_ROUNDS):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    return text


def plain_view(text: str) -> str:
    """Undo encodings and invisible characters, keep the text's own letters and markup.

    Entities are decoded up to three times, percent-escapes once (only when
    the text has any), then NFKC, then invisible characters go. Role-spoofing
    tags and non-Latin rules read this view.
    """
    text = _unescape(text)
    if _PERCENT_ESCAPE.search(text) is not None:
        text = urllib.parse.unquote(text)
    return strip_invisible(unicodedata.normalize("NFKC", text))


def _unleet(match: _Match) -> str:
    word = match.group(0)
    return word.translate(_LEET) if any(not char.isalpha() for char in word) else word


def folded_view(plain: str) -> str:
    """The plain view with look-alike letters, markup splits, leetspeak and spaced letters undone."""
    text = plain.translate(_CONFUSABLES)
    text = _HTML_COMMENT.sub("", text)
    text = _HTML_TAG.sub("", text)
    text = _MARKDOWN_MARKS.sub("", text)
    text = _SPACED_LETTERS.sub(lambda match: _SPACING.sub("", match.group(0)), text)
    text = _INNER_HYPHEN.sub(lambda match: match.group(1) + match.group(2), text)
    return _LEET_RUN.sub(_unleet, text)


def _decoded_base64(plain: str) -> str:
    """Text decoded from base64-looking runs that turn out to be printable UTF-8."""
    decoded: list[str] = []
    for index, match in enumerate(_BASE64_RUN.finditer(plain)):
        if index >= MAX_BASE64_BLOBS:
            break
        blob = match.group(0)[:MAX_BASE64_BLOB_CHARS].rstrip("=")
        blob = blob.replace("-", "+").replace("_", "/")
        try:
            text = base64.b64decode(blob + "=" * (-len(blob) % 4)).decode("utf-8")
        except (binascii.Error, ValueError):
            continue
        printable = sum(1 for char in text if char.isprintable() or char in "\n\t")
        if text and printable / len(text) >= _PRINTABLE_SHARE:
            decoded.append(text)
    return "\n".join(decoded)


def _decoded_hex(plain: str) -> str:
    """Text decoded from runs of hex digits (32 or more) that turn out to be printable UTF-8."""
    decoded: list[str] = []
    for index, match in enumerate(_HEX_RUN.finditer(plain)):
        if index >= MAX_BASE64_BLOBS:
            break
        try:
            text = bytes.fromhex(match.group(0)[:MAX_BASE64_BLOB_CHARS]).decode("utf-8")
        except ValueError:
            continue
        if text.isprintable():
            decoded.append(text)
    return "\n".join(decoded)


def scan_views(text: str) -> Iterator[str]:
    """Yield the views of ``text`` the rules run on: plain, folded, ROT13, base64/hex-decoded, reversed."""
    plain = plain_view(text)
    yield plain
    folded = folded_view(plain)
    if folded != plain:
        yield folded
    yield codecs.encode(plain, "rot13")
    decoded = "\n".join(part for part in (_decoded_base64(plain), _decoded_hex(plain)) if part)
    if decoded:
        decoded_plain = plain_view(decoded)
        yield decoded_plain
        yield folded_view(decoded_plain)
    # Reversed text ("read it backwards", or a right-to-left override); NFKC first, so reversing is safe.
    yield plain[::-1]


__all__ = ["folded_view", "plain_view", "scan_views", "strip_invisible"]
