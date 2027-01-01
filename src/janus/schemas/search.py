"""What the search field of the web app gets back (``api/search.py``)."""

from pydantic import BaseModel


class SearchHit(BaseModel):
    """One thing found; ``id`` is what the source's own page opens it with."""

    source: str
    id: int | str
    title: str
    snippet: str = ""
    when: str | None = None


class SourceNotSearched(BaseModel):
    """A source that could not answer, and why."""

    source: str
    reason: str


class SearchResult(BaseModel):
    """The merged hits of one search, and the sources that are missing from it."""

    hits: list[SearchHit]
    searched: list[str]
    not_searched: list[SourceNotSearched]
