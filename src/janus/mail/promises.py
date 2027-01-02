"""Promises with a date in mail the user sent: "I'll send you the figures by Friday".

Found by wording alone, in English and German, with no model: a sentence of the user's own text that commits to
doing something and names a day. It is a coarse net on purpose. What it finds becomes a suggested task the user
accepts or skips (``mail/sent.py``), never a task by itself, and a promise worded another way is simply not found.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

#: Longest sentence kept as a task title.
TITLE_CHARS = 140

_DOING_EN = (
    r"send|get back|deliver|finish|share|provide|call|check|look into|let you know|reply|respond|update|prepare|"
    r"review|follow up|do it|have it|write|forward|confirm|come back|pay|book|bring|fix|sign|return|submit|take care"
)
_DOING_DE = (
    r"schick|send|meld|liefer|kümmer|geb|erledig|mach|prüf|ruf|schreib|antwort|bestätig|bereit|zahl|überweis|buch|"
    r"bring|klär|reich|leit|unterschreib|fertig|lieg|hab|bekomm|erh[aä]lt|hör"
)
_COMMITS = (
    re.compile(rf"\b(?:i|we)(?:['’]ll| will| shall)\b.*?\b(?:{_DOING_EN})", re.IGNORECASE),
    re.compile(rf"\b(?:i['’]m|i am|we['’]re|we are) going to\b.*?\b(?:{_DOING_EN})", re.IGNORECASE),
    re.compile(r"\byou(?:['’]ll| will) (?:have|get|receive|hear)\b", re.IGNORECASE),
    re.compile(rf"\b(?:ich|wir) (?:werden?\b.*?\b(?:{_DOING_DE})|(?:{_DOING_DE})\w*)", re.IGNORECASE),
    re.compile(rf"\b(?:{_DOING_DE})\w* (?:ich|wir)\b", re.IGNORECASE),
    re.compile(rf"\bwerden? (?:ich|wir)\b.*?\b(?:{_DOING_DE})", re.IGNORECASE),
    re.compile(r"\b(?:bekommst du|bekommen sie|erhältst du|erhalten sie|hörst du|hören sie)\b", re.IGNORECASE),
)
_NOT = re.compile(r"n['’]t\b|\b(?:not|never|nicht|kein\w*|nie)\b", re.IGNORECASE)

_WEEKDAYS = {
    name: index
    for index, names in enumerate(
        (
            ("monday", "montag"),
            ("tuesday", "dienstag"),
            ("wednesday", "mittwoch"),
            ("thursday", "donnerstag"),
            ("friday", "freitag"),
            ("saturday", "samstag", "sonnabend"),
            ("sunday", "sonntag"),
        )
    )
    for name in names
}
_MONTHS = {
    name: index + 1
    for index, names in enumerate(
        (
            ("january", "januar", "jan"),
            ("february", "februar", "feb"),
            ("march", "märz", "mar"),
            ("april", "apr"),
            ("may", "mai"),
            ("june", "juni", "jun"),
            ("july", "juli", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oktober", "oct", "okt"),
            ("november", "nov"),
            ("december", "dezember", "dec", "dez"),
        )
    )
    for name in names
}
_MONTH_NAMES = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAY = re.compile(rf"\b({'|'.join(_WEEKDAYS)})s?\b", re.IGNORECASE)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DOTTED = re.compile(r"\b(\d{1,2})\.\s?(\d{1,2})\.(\d{4}|\d{2})?(?!\d)")
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th|\.)? ?(?:of )?({_MONTH_NAMES})\b", re.IGNORECASE)
_MONTH_DAY = re.compile(rf"\b({_MONTH_NAMES})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b", re.IGNORECASE)
_RELATIVE: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:day after tomorrow|übermorgen)\b", re.IGNORECASE), "in two days"),
    (re.compile(r"\b(?:tomorrow|morgen)\b", re.IGNORECASE), "tomorrow"),
    (re.compile(r"\b(?:today|tonight|heute)\b", re.IGNORECASE), "today"),
    (re.compile(r"\b(?:next week|nächste[rn]? woche|kommende[rn]? woche)\b", re.IGNORECASE), "next week"),
    (re.compile(r"\b(?:end of (?:the |this )?week|this week|ende der woche|diese woche|wochenende)\b", re.I), "week"),
    (re.compile(r"\b(?:end of (?:the |this )?month|ende des monats|monatsende)\b", re.IGNORECASE), "month"),
)
#: A new line, or the end of a sentence; "3. Februar" is none.
_SENTENCES = re.compile(r"\n+|(?<=[.!?])(?<!\d\.)\s+(?=[A-ZÄÖÜ])")


@dataclass(frozen=True, slots=True)
class Promise:
    """What the user said they would do, and by when."""

    text: str
    due: date


def _friday(day: date, weeks: int = 0) -> date:
    ahead = (4 - day.weekday()) % 7
    return day + timedelta(days=ahead + 7 * weeks)


def _next(month: int, day: int, year: int | None, sent_on: date) -> date | None:
    try:
        if year is not None:
            return date(year + 2000 if year < 100 else year, month, day)
        found = date(sent_on.year, month, day)
        return found if found >= sent_on else date(sent_on.year + 1, month, day)
    except ValueError:
        return None


def _relative(kind: str, sent_on: date) -> date:
    if kind == "week":
        return _friday(sent_on)
    if kind == "next week":
        return _friday(sent_on - timedelta(days=sent_on.weekday()), 1)
    if kind == "month":
        return sent_on.replace(day=calendar.monthrange(sent_on.year, sent_on.month)[1])
    return sent_on + timedelta(days={"today": 0, "tomorrow": 1, "in two days": 2}[kind])


def day_named(sentence: str, sent_on: date) -> date | None:
    """The day a sentence names, read from the day the mail was sent; ``None`` when it names none."""
    if found := _ISO.search(sentence):
        return _next(int(found[2]), int(found[3]), int(found[1]), sent_on)
    if found := _DOTTED.search(sentence):
        return _next(int(found[2]), int(found[1]), int(found[3]) if found[3] else None, sent_on)
    if found := _DAY_MONTH.search(sentence):
        return _next(_MONTHS[found[2].lower()], int(found[1]), None, sent_on)
    if found := _MONTH_DAY.search(sentence):
        return _next(_MONTHS[found[1].lower()], int(found[2]), None, sent_on)
    for pattern, kind in _RELATIVE:
        if pattern.search(sentence):
            return _relative(kind, sent_on)
    if found := _WEEKDAY.search(sentence):
        ahead = (_WEEKDAYS[found[1].lower()] - sent_on.weekday()) % 7 or 7
        return sent_on + timedelta(days=ahead)
    return None


def find(own_text: str, sent_on: date) -> Promise | None:
    """The first sentence of the user's own text that promises something by a day, or ``None``."""
    for raw in _SENTENCES.split(own_text):
        sentence = " ".join(raw.split())
        if not sentence or sentence.endswith("?") or _NOT.search(sentence):
            continue
        if not any(pattern.search(sentence) for pattern in _COMMITS):
            continue
        due = day_named(sentence, sent_on)
        if due is not None:
            return Promise(sentence[:TITLE_CHARS].rstrip(), due)
    return None
