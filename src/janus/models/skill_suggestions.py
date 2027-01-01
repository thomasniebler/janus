"""Skill suggestions: skills Janus wrote from what the user keeps asking for (``services/skill_proposer.py``)."""

import enum

from sqlalchemy import JSON, Column, DateTime, Integer, String, Text

from janus import database
from janus.time_utils import utcnow


class SkillSuggestionStatus(str, enum.Enum):
    """What became of a recurring request the nightly run looked at."""

    #: The written skill waits for the user.
    OPEN = "open"
    #: The user saved it to the library.
    SAVED = "saved"
    #: The user said it is not useful.
    DISMISSED = "dismissed"
    #: Janus's own check found no skill worth writing; never shown.
    REJECTED = "rejected"


class SkillSuggestion(database.Base):
    """A recurring request and the skill written for it. Its requests are not looked at again, whatever the status."""

    __tablename__ = "skill_suggestions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    status = Column(String(16), nullable=False, default=SkillSuggestionStatus.OPEN.value)
    #: What the user wants done, in one line.
    goal = Column(String(200), nullable=False)
    #: The written skill; ``NULL`` when the check rejected it.
    name = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    #: What Janus would do from now on: a few short lines for the card.
    summary = Column(JSON, nullable=True)
    content = Column(Text, nullable=True)
    #: The library skill this is a new version of, if any.
    extends_skill_id = Column(Integer, nullable=True)
    #: The assistant messages that handled the requests.
    message_ids = Column(JSON, nullable=False, default=list)
    #: In how many different chats; each day of the main chat counts as one.
    chats = Column(Integer, nullable=False)
    last_asked_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


__all__ = ["SkillSuggestion", "SkillSuggestionStatus"]
