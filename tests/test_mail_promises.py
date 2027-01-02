"""Promises with a date in sent mail are found by their wording (#240)."""

from datetime import date

import pytest

from janus.mail import promises

#: A Wednesday.
SENT = date(2027, 1, 6)


@pytest.mark.parametrize(
    ("text", "due"),
    [
        ("Hi Anna,\nI'll send you the figures by Friday.\nBest, T", date(2027, 1, 8)),
        ("I will get back to you tomorrow with the numbers.", date(2027, 1, 7)),
        ("We'll deliver the draft on January 12.", date(2027, 1, 12)),
        ("I am going to review the contract by the 15th of January.", date(2027, 1, 15)),
        ("You will have the offer by end of the week.", date(2027, 1, 8)),
        ("I'll call you next week.", date(2027, 1, 15)),
        ("I'll pay the invoice by 2027-02-01.", date(2027, 2, 1)),
        ("I will send it on Wednesday.", date(2027, 1, 13)),
        ("Ich schicke dir die Zahlen bis Freitag.", date(2027, 1, 8)),
        ("Morgen melde ich mich mit dem Angebot.", date(2027, 1, 7)),
        ("Ich werde den Vertrag bis zum 15.01. prüfen.", date(2027, 1, 15)),
        ("Wir liefern am 3. Februar.", date(2027, 2, 3)),
        ("Die Unterlagen bekommen Sie übermorgen.", date(2027, 1, 8)),
        ("Das erledige ich bis Ende des Monats.", date(2027, 1, 31)),
        ("Ich überweise den Betrag am 02.01.", date(2028, 1, 2)),
        ("Ich kümmere mich nächste Woche darum.", date(2027, 1, 15)),
    ],
)
def test_a_commitment_with_a_day_is_a_promise(text, due):
    """English and German, relative days, weekdays and dates; a date that passed this year means next year."""
    found = promises.find(text, SENT)
    assert found is not None and found.due == due
    assert found.text in " ".join(text.split())


@pytest.mark.parametrize(
    "text",
    [
        "I'll send you the figures.",  # no day
        "Can you send me the figures by Friday?",  # a question, and not the user's promise
        "Will I get the figures by Friday?",
        "I won't make it by Friday.",
        "Ich schaffe es nicht bis Freitag.",
        "The meeting is on Friday.",
        "Thanks for the figures you sent on Monday.",
        "I will be on vacation until Friday.",  # names a day, promises nothing to do
        "Ich werde am 31.02. liefern.",  # no such day
        "",
    ],
)
def test_what_promises_nothing_is_left_alone(text):
    """No day, a question, a refusal, or a day without a commitment."""
    assert promises.find(text, SENT) is None


def test_the_first_promise_counts_and_long_sentences_are_cut():
    """One suggestion per mail; its title stays readable."""
    text = "Thanks! I'll check the numbers tomorrow. I'll send the report on Friday."
    assert promises.find(text, SENT) == promises.Promise("I'll check the numbers tomorrow.", date(2027, 1, 7))
    long = "I'll send " + "the very long list of things " * 10 + "by Friday."
    assert len(promises.find(long, SENT).text) <= promises.TITLE_CHARS
