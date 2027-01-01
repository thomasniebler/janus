"""Query words for the substring searches over chat history and stored mail.

A search should find "Rechnungen" when the user asks for "Rechnung", "Häuser"
for "Haus" and "invoices" for "invoice". Both stores are searched with ``LIKE``
on two database backends, so the word forms are handled on the query side: each
word is cut to a stem that its other forms contain, and gets a few spellings
with and without umlauts. No index and no language detection are involved.
"""

from __future__ import annotations

MIN_TERM_CHARS = 3
MAX_TERMS = 8
#: A stem is never shorter than this, so that it still says something.
MIN_STEM_CHARS = 4
MAX_VARIANTS = 6

#: Endings of German and English word forms, longest first.
_ENDINGS = ("ungen", "innen", "ies", "ing", "ern", "en", "er", "es", "em", "ed", "e", "n", "s")
#: What a cut ending leaves behind where the stem would otherwise lose letters.
_RESTORED = {"ungen": "ung", "innen": "in"}
_UMLAUTS = {"ä": "a", "ö": "o", "ü": "u", "ß": "ss"}
_SPELLED_OUT = {"ae": "ä", "oe": "ö", "ue": "ü"}


def terms(query: str) -> list[str]:
    """The words of ``query`` worth searching for, in order and without repeats.

    Words shorter than three characters are left out, unless nothing else is there: then the whole
    query is the one term.
    """
    cleaned = " ".join(query.split())
    words = [word for word in cleaned.split() if len(word) >= MIN_TERM_CHARS]
    return list(dict.fromkeys(words or ([cleaned] if cleaned else [])))[:MAX_TERMS]


def stem(word: str) -> str:
    """``word`` in lower case without the ending of its form; words with digits or signs stay whole."""
    lowered = word.lower()
    if not lowered.isalpha():
        return lowered
    for ending in _ENDINGS:
        if lowered.endswith(ending):
            cut = lowered[: -len(ending)] + _RESTORED.get(ending, "")
            if len(cut) >= MIN_STEM_CHARS:
                return cut
    return lowered


def _umlaut_spellings(text: str) -> list[str]:
    """``text`` as it may be written elsewhere: umlauts folded, spelled out, or put on one vowel."""
    folded = "".join(_UMLAUTS.get(char, char) for char in text)
    spellings = [folded]
    for plain, umlaut in _SPELLED_OUT.items():
        if plain in text:
            spellings.append(text.replace(plain, umlaut))
    if folded == text:
        # "haus" also asks for "häus(er)": the umlaut of a plural sits on the last such vowel.
        position = max(text.rfind(vowel) for vowel in "aou")
        if position > 0 and text[position - 1 : position + 1] == "au":
            position -= 1  # "au" becomes "äu"
        if position >= 0:
            umlaut = {"a": "ä", "o": "ö", "u": "ü"}[text[position]]
            spellings.append(text[:position] + umlaut + text[position + 1 :])
    return spellings


def variants(word: str) -> list[str]:
    """What to look for as a substring to find ``word`` in any of its forms, the stem first.

    ``LIKE`` ignores case for ASCII letters only, so a spelling that begins with an umlaut is also
    listed capitalised.
    """
    base = stem(word)
    found = [base]
    if base.isalpha():
        found += _umlaut_spellings(base)
    found += [spelling.capitalize() for spelling in found if not spelling[:1].isascii()]
    return list(dict.fromkeys(found))[:MAX_VARIANTS]


def like_patterns(word: str) -> list[str]:
    """``LIKE`` patterns for the variants of ``word``; the backslash is the escape character."""
    return [
        "%" + variant.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for variant in variants(word)
    ]


def matches(word: str, text: str | None) -> bool:
    """Whether ``text`` holds ``word`` in one of its forms."""
    folded = (text or "").casefold()
    return any(variant.casefold() in folded for variant in variants(word))
