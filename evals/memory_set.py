"""Golden questions for memory retrieval: facts with made-up names, and for each question the facts it must find.

Used by ``evals.memory`` and, with the keyword ranking alone, by the test suite in CI. ``kind`` says what a
question tests, so a change to the write gate, aliases or consolidation can be judged per kind:

* ``plain``: the question uses the fact's own words.
* ``word_form``: another form of a word (plural, verb form, German ending).
* ``abbreviation``: the fact is stored under a full name, the question uses its short form, or the other way round.
* ``entity``: two people or projects with similar names; only the right one counts.
* ``paraphrase``: other words for the same thing (needs meaning, not words).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Fact:
    """One stored memory fact."""

    key: str
    summary: str
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class Question:
    """What the user asks, the facts that answer it, and what the question tests."""

    text: str
    expected: tuple[str, ...]
    kind: str


FACTS: tuple[Fact, ...] = (
    Fact("daycare", "Mila goes to the Sonnenschein daycare", "Pick-up is at 15:30, on Fridays at 14:00."),
    Fact("dentist", "The family dentist is Dr. Okafor in Lindenstrasse", "Check-ups every six months."),
    Fact("allergy", "Jonas is allergic to hazelnuts", "He carries an auto-injector."),
    Fact("car", "The car is a blue Skoda Octavia estate", "Winter tyres are stored at the Reifen Brandt garage."),
    Fact(
        "nbp", "Works on the Northern Bridge Project", "Short name NBP. The steering meeting is every second Tuesday."
    ),
    Fact("nbp-lead", "Katarina Welle leads the Northern Bridge Project", "She prefers short written updates."),
    Fact("sbp", "The Southern Bypass Plan is led by Karin Weller", "It is a different project with a different team."),
    Fact("qa-guild", "Takes part in the Quality Assurance guild", "Meets on the first Monday of a month."),
    Fact("coffee", "Drinks oat milk flat whites, no sugar"),
    Fact("running", "Trains for the Hafenlauf half marathon in May", "Long runs on Sundays."),
    Fact("landlord", "The landlord is Mr. Przybylski", "Repairs are reported by mail to the property office."),
    Fact("bank", "Has the household account at Nordufer Bank", "The standing order for rent leaves on the 28th."),
    Fact("sister", "His sister Annika lives in Gothenburg", "Her birthday is on 3 March."),
    Fact("annika-colleague", "Annika Sorge is a colleague in accounting", "She handles travel expenses."),
    Fact("vet", "The cat Pixel goes to the vet practice Dr. Yilmaz", "Vaccination is due every autumn."),
    Fact("wifi", "The guest network at home is called Gartenhaus"),
    Fact("reading", "Prefers non-fiction about urban planning", "Reads on the e-reader in the evening."),
    Fact("meetings", "Keeps Wednesday mornings free of meetings", "Used for focused work."),
    Fact("hr", "Human Resources contact is Mr. Adeyemi", "Questions about parental leave go to him."),
    Fact("bike", "Cycles to work when it does not rain", "The bicycle is serviced at Radhaus Kern."),
)

QUESTIONS: tuple[Question, ...] = (
    Question("When do I pick up Mila from daycare?", ("daycare",), "plain"),
    Question("Who is our dentist?", ("dentist",), "plain"),
    Question("What is Jonas allergic to?", ("allergy",), "plain"),
    Question("Where are the winter tyres stored?", ("car",), "plain"),
    Question("What is the guest network called?", ("wifi",), "plain"),
    Question("Which bank has the household account?", ("bank",), "plain"),
    Question("Who is the landlord?", ("landlord",), "plain"),
    Question("allergies", ("allergy",), "word_form"),
    Question("dentists", ("dentist",), "word_form"),
    Question("Wann hole ich Mila in der Kita Sonnenschein ab?", ("daycare",), "word_form"),
    Question("cycling", ("bike",), "word_form"),
    Question("meeting-free mornings", ("meetings",), "word_form"),
    Question("What is NBP?", ("nbp",), "abbreviation"),
    Question("When is the NBP steering meeting?", ("nbp",), "abbreviation"),
    Question("Who do I ask in HR about parental leave?", ("hr",), "abbreviation"),
    Question("When does the QA guild meet?", ("qa-guild",), "abbreviation"),
    Question("QA", ("qa-guild",), "abbreviation"),
    Question("Who is my HR contact?", ("hr",), "abbreviation"),
    Question("Northern Bridge", ("nbp", "nbp-lead"), "abbreviation"),
    Question("Who leads the Northern Bridge Project?", ("nbp-lead",), "entity"),
    Question("Karin Weller", ("sbp",), "entity"),
    Question("Katarina Welle", ("nbp-lead",), "entity"),
    Question("When is my sister Annika's birthday?", ("sister",), "entity"),
    Question("Annika in accounting", ("annika-colleague",), "entity"),
    Question("What should I order for him at the café?", ("coffee",), "paraphrase"),
    Question("Which pet do we have?", ("vet",), "paraphrase"),
    Question("What race is coming up?", ("running",), "paraphrase"),
)

KINDS = ("plain", "word_form", "abbreviation", "entity", "paraphrase")

__all__ = ["FACTS", "KINDS", "QUESTIONS", "Fact", "Question"]
