"""What one memory review did, and the line its run shows (``memory_review``)."""

from __future__ import annotations

from dataclasses import dataclass

from janus.services import knowledge_extraction as budget


@dataclass
class ReviewSummary:
    """What one memory review did."""

    chats_read: int = 0
    learned: int = 0
    chats_left: int = 0
    one_offs: int = 0
    moved: int = 0
    checked: int = 0
    confirmed: int = 0
    corrected: int = 0
    contradicted: int = 0
    unsupported: int = 0
    unusable: int = 0
    merged: int = 0
    archived_by_merge: int = 0
    promoted: int = 0
    promotion_ran: bool = False
    sorted: int = 0
    skills: int = 0
    due_left: int = 0
    #: Old, often used facts the user is now asked about (``memory_aging``).
    asked: int = 0
    #: Entries the learning step could not tell from a one-off and asks the user about (``memory_proposals``).
    unsure: int = 0
    #: Merges of overlapping facts proposed to the user.
    merges_proposed: int = 0
    budget_reached: bool = False

    @property
    def changed(self) -> bool:
        """Whether the review changed what a fact says or whether it can be promoted."""
        return any((self.learned, self.confirmed, self.corrected, self.contradicted, self.unsupported, self.merged))

    @property
    def ask_rate(self) -> float:
        """The share of the night's new entries Janus asked about instead of deciding itself."""
        picked_up = self.learned + self.unsure
        return self.unsure / picked_up if picked_up else 0.0

    def text(self) -> str:
        """One line for the trigger run's output."""
        if not any(
            (
                self.chats_read,
                self.one_offs,
                self.moved,
                self.checked,
                self.merged,
                self.promotion_ran,
                self.sorted,
                self.skills,
                self.asked,
                self.unsure,
                self.merges_proposed,
                self.budget_reached,
            )
        ):
            return "Memory is up to date: no facts were due for review."
        line = (
            f"Memory review: checked {self.checked} facts against their conversations ({self.confirmed} confirmed, "
            f"{self.corrected} corrected, {self.contradicted} contradicted and archived, {self.unsupported} "
            "not supported)."
        )
        if self.chats_read:
            line += f" Read {self.chats_read} chats and learned {self.learned} facts."
        if self.unsure:
            line += f" Asks whether to remember {self.unsure} more ({self.ask_rate:.0%} of what it picked up)."
        line += f" Archived {self.one_offs} entries that are no facts." if self.one_offs else ""
        line += f" Moved {self.moved} entries to the topic they are about." if self.moved else ""
        line += f" {self.unusable} answers were unusable and will be retried." if self.unusable else ""
        if self.merged:
            line += f" Merged {self.archived_by_merge} overlapping facts into {self.merged}."
        line += f" Proposed {self.merges_proposed} merges of overlapping facts." if self.merges_proposed else ""
        if self.promotion_ran:
            line += f" The memory index now holds {self.promoted} facts chosen by the review."
        line += f" Sorted {self.sorted} facts by what they are about." if self.sorted else ""
        line += f" Wrote {self.skills} skill suggestions." if self.skills else ""
        line += f" Asked whether {self.asked} old facts are still true." if self.asked else ""
        if self.budget_reached:
            line += f" Stopped: {budget.BUDGET_REACHED}."
        elif self.chats_left:
            line += f" {self.chats_left} more chats wait for the next run."
        elif self.due_left:
            line += f" {self.due_left} more facts wait for the next run."
        return line
