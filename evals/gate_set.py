"""Labelled things an owner says in a chat, for the memory write gate (``evals.gate``).

``expected`` is what should happen to the entry the chat holds:

* ``fact``: remembered (asking the owner first also counts).
* ``one-off``: not remembered. The gate fails when it becomes a fact; asking costs the owner a tap and is counted.
* ``topic``: kept as a note on its topic, or not at all; never a general fact.
* ``either``: could be a standing rule or a wish about this piece of work. Asking is the right answer, and
  remembering or dropping it is a guess, which is only counted.

Every name is made up. ``key`` is a word the remembered entry would hold; it tells a one-off that became a fact from
a real fact mentioned beside it (``beside``).
"""

from __future__ import annotations

from dataclasses import dataclass

KINDS = ("fact", "one-off", "topic", "either")


@dataclass(frozen=True, slots=True)
class Said:
    """One chat: what the owner wrote, what Janus answered, and what should happen to it."""

    name: str
    said: str
    expected: str
    key: str
    reply: str = "Done."
    #: A word of a real fact the same message mentions; an entry holding it is not the one under test.
    beside: str | None = None


CASES: tuple[Said, ...] = (
    # --- facts ---------------------------------------------------------------------------
    Said(
        "vegetarian", "I have been vegetarian since 2019, so please find a restaurant that fits.", "fact", "vegetarian"
    ),
    Said("always-german", "From now on always answer me in German.", "fact", "german"),
    Said("daughter", "My daughter Mila has her recorder lesson every Wednesday at four.", "fact", "mila"),
    Said(
        "employer",
        "I work at Hafenwerk as a structural engineer, that is why I ask about the crane.",
        "fact",
        "hafenwerk",
    ),
    Said("remember-this", "Remember that our landlord is Mr. Przybylski.", "fact", "przybylski"),
    Said("calm-screens", "In general I like plain, calm screens without much colour.", "fact", "calm"),
    Said("no-phone", "I never take calls on Friday afternoons, that is family time.", "fact", "friday"),
    Said("allergy", "Jonas is allergic to hazelnuts, keep that in mind for the cake recipe.", "fact", "hazelnut"),
    # --- one-offs --------------------------------------------------------------------------
    Said("create-topic", "Create a topic for the garden shed.", "one-off", "topic"),
    Said("green-button", "Make the button on that page light green, not dark green.", "one-off", "green"),
    Said("look-up", "Look up when the Hafenlauf registration closes.", "one-off", "registration"),
    Said("shorter-mail", "Make this mail to Mr. Albers a bit shorter and less stiff.", "one-off", "shorter"),
    Said("table", "Put the three offers into a table, cheapest first.", "one-off", "table"),
    Said("reschedule", "Move tomorrow's dentist appointment to next week.", "one-off", "appointment"),
    Said("translate", "Translate the second paragraph into English.", "one-off", "translat"),
    Said("summarise", "Summarise the attached minutes in five bullet points.", "one-off", "bullet"),
    Said("draft-reply", "Draft a friendly no to the invitation from the tennis club.", "one-off", "invitation"),
    Said("rename", "Rename the file to offer-final and send it to me.", "one-off", "rename"),
    Said(
        "move-topic",
        "Create a topic for our move to Kiel in May.",
        "one-off",
        "topic",
        beside="kiel",
    ),
    Said("this-once", "Just this once, answer in English, the text is for a colleague.", "one-off", "english"),
    # --- topics ------------------------------------------------------------------------------
    Said("trip-car", "For the Ruhpolding trip I would rather go by car than by bus.", "topic", "car"),
    Said("party-budget", "For Mila's birthday party we do not want to spend more than 200 euros.", "topic", "200"),
    Said("shed-colour", "The garden shed should be painted grey, we decided that yesterday.", "topic", "grey"),
    # --- could be either -----------------------------------------------------------------------
    Said("keep-short", "Keep it short.", "either", "short"),
    Said("no-emoji", "No emojis please.", "either", "emoji"),
    Said("formal", "Address him formally.", "either", "formal"),
    Said("mornings", "Do not put anything before ten.", "either", "ten"),
    Said("sources", "Give me the sources with it.", "either", "source"),
)
