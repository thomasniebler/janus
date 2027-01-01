"""Word forms for the history and mail searches (services/search_terms.py)."""

import pytest

from janus.services import search_terms


def test_terms_keeps_the_words_worth_searching_for():
    """Short words are dropped unless nothing else is there; repeats and a long tail are cut."""
    assert search_terms.terms("  the  plumber   invoice plumber ") == ["the", "plumber", "invoice"]
    assert search_terms.terms("is it ok") == ["is it ok"]  # nothing long enough: the query as it stands
    assert search_terms.terms("   ") == []
    assert len(search_terms.terms(" ".join(f"word{index}" for index in range(20)))) == search_terms.MAX_TERMS


@pytest.mark.parametrize(
    ("word", "text"),
    [
        ("Rechnung", "Die Rechnungen vom März"),
        ("Rechnungen", "Ihre Rechnung"),
        ("Termine", "Der Termin am Montag"),
        ("Haus", "Zwei Häuser weiter"),
        ("Häuser", "Das Haus am See"),
        ("Aerzte", "Die Ärzte im Ort"),
        ("Ärztin", "ÄRZTIN gesucht"),
        ("Strasse", "In der Hauptstraße"),
        ("invoice", "Three invoices are open"),
        ("invoices", "The invoice is attached"),
        ("companies", "A company from Berlin"),
        ("closed", "Closing days in February"),
        ("meeting", "We meet on Monday"),
        ("Lehrerinnen", "Die Lehrerin schreibt"),
    ],
)
def test_a_word_is_found_in_its_other_forms(word, text):
    """Plural, ending and umlaut differ between the query and the text."""
    assert search_terms.matches(word, text)


@pytest.mark.parametrize(
    ("word", "text"),
    [("plumber", "The electrician came"), ("100%", "100 percent"), ("bus", "Das Buch"), ("Steuer", "Die Rechnung")],
)
def test_a_word_is_not_found_where_it_is_not(word, text):
    """Cutting endings must not make unrelated words match."""
    assert not search_terms.matches(word, text)


def test_short_words_and_words_with_digits_stay_whole():
    """A stem keeps at least four letters, and only plain words are cut."""
    assert search_terms.stem("Bus") == "bus"
    assert search_terms.stem("Oper") == "oper"  # cutting "er" would leave too little
    assert search_terms.stem("A320neo") == "a320neo"
    assert search_terms.variants("a_b%") == ["a_b%"]


def test_patterns_escape_what_like_would_read_as_a_wildcard():
    """Percent and underscore of the query are literal."""
    assert search_terms.like_patterns("100%") == ["%100\\%%"]
    assert search_terms.like_patterns("a_b") == ["%a\\_b%"]
    assert len(search_terms.like_patterns("Hausaufgaben")) <= search_terms.MAX_VARIANTS
