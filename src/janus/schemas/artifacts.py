"""Schemas for artifacts: what Janus made and the user keeps."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from janus.schemas.topics import ArtifactSummary


class ArtifactSource(BaseModel):
    """Where a version was made."""

    kind: Literal["chat", "automation"]
    id: int
    title: str


class ArtifactVersion(BaseModel):
    """One version of an artifact, without its content."""

    number: int
    #: What changed, in a few words.
    note: str | None = None
    created_at: datetime
    source: ArtifactSource | None = None


class ArtifactDetail(ArtifactSummary):
    """An artifact and all its versions, newest first."""

    versions: list[ArtifactVersion]


class ArtifactContent(BaseModel):
    """What one version holds; all ``None`` when only Google has it."""

    number: int
    #: Markdown.
    text: str | None = None
    #: A table or chart block of ``services/ui_blocks.py``.
    block: dict[str, Any] | None = None
    image_url: str | None = None


class ArtifactRename(BaseModel):
    """A new title."""

    title: str = Field(min_length=1, max_length=200)
