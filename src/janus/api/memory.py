"""REST API router for agent memory management."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.services import memory_proposals
from janus.services.memory_service import MemoryFactNotFoundError, MemoryService

router = APIRouter(prefix="/api/memory", tags=["memory"])


class AgentMemoryFactResponse(BaseModel):
    """Serialized response for a stored memory fact."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    summary: str
    detail: str | None
    source: str
    status: str
    source_conversation_id: int | None
    compacted_into_id: int | None
    created_at: datetime
    updated_at: datetime
    last_accessed_at: datetime | None
    #: Times Janus's memory tools returned the fact.
    access_count: int = 0
    #: ``unverified``, ``confirmed``, ``corrected``, ``unsupported``, ``contradicted``,
    #: ``one-off`` or ``moved`` (memory review).
    verification: str = models.AgentMemoryVerification.UNVERIFIED.value
    verified_at: datetime | None = None
    #: The exact passage of the source conversation that supports the fact.
    evidence_quote: str | None = None
    #: When the memory review checks the fact again (``None``: at its next run).
    review_due_at: datetime | None = None
    #: Chosen by the memory review for the memory index.
    promoted: bool = False
    #: The user's override: ``pinned``, ``hidden``, or ``None`` (the memory review decides).
    pin: str | None = None
    #: Pinned, or promoted and not hidden.
    in_memory_index: bool = False
    #: ``people``, ``habits``, ``likes``, ``ongoing`` or ``other``; ``None`` until the memory review sorts the fact.
    category: str | None = None
    #: When the user last wrote, edited or confirmed the fact themselves.
    user_confirmed_at: datetime | None = None
    #: Since when Janus asks whether the fact is still true; ``None`` when it does not ask.
    confirm_asked_at: datetime | None = None


class AgentMemoryFactPin(BaseModel):
    """Request schema for pinning a fact into the memory index, hiding it, or handing it back to the review."""

    pin: models.AgentMemoryPin | None = None


class AgentMemoryFactCreate(BaseModel):
    """Request schema for creating a user-authored fact."""

    summary: str
    detail: str | None = None
    category: models.AgentMemoryCategory | None = None

    @field_validator("summary")
    @classmethod
    def summary_must_not_be_blank(cls, v: str) -> str:
        """Reject summaries that are empty or contain only whitespace."""
        if not v.strip():
            raise ValueError("summary must not be blank")
        return v


class AgentMemoryFactUpdate(BaseModel):
    """Request schema for editing a fact's summary, detail and/or category (JAN-224).

    An omitted field is left unchanged; an empty ``detail`` clears it. Sending the
    summary, even unchanged, confirms the fact; a category alone does not.
    ``confirmed`` alone confirms the fact and leaves its text as it is.
    """

    summary: str | None = None
    detail: str | None = None
    category: models.AgentMemoryCategory | None = None
    confirmed: bool = False

    @field_validator("summary")
    @classmethod
    def summary_must_not_be_blank(cls, v: str | None) -> str | None:
        """Reject a summary that is empty or contains only whitespace."""
        if v is not None and not v.strip():
            raise ValueError("summary must not be blank")
        return v


class AgentMemoryCompactionRunResponse(BaseModel):
    """Serialized response for a compaction run."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    result_summary: str | None
    error_message: str | None
    facts_considered: int
    facts_archived: int
    facts_created: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class MemoryProposalSource(BaseModel):
    """A fact a proposed merge would replace."""

    id: int
    summary: str
    detail: str | None


class MemoryProposalResponse(BaseModel):
    """A change to memory that waits for the user's word."""

    id: int
    #: ``fact`` (Janus is unsure whether to remember it) or ``merge`` (one fact for several that overlap).
    kind: str
    summary: str
    detail: str | None
    #: For a ``fact``: the user's own words it comes from.
    quote: str | None
    source_conversation_id: int | None
    created_at: datetime
    #: For a ``merge``: the facts it would replace.
    replaces: list[MemoryProposalSource]


class MemoryProposalAnswer(BaseModel):
    """The user's word on a proposal; ``summary`` is their own wording for what is remembered."""

    accept: bool
    summary: str | None = None


@router.get("/proposals", response_model=list[MemoryProposalResponse])
def list_memory_proposals(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The changes to memory that wait for the user's word, the oldest first."""
    return [
        MemoryProposalResponse(
            id=proposal.fact.id,
            kind=proposal.kind,
            summary=proposal.fact.summary,
            detail=proposal.fact.detail,
            quote=None if proposal.replaces else proposal.fact.evidence_quote,
            source_conversation_id=proposal.fact.source_conversation_id,
            created_at=proposal.fact.created_at,
            replaces=[MemoryProposalSource(id=f.id, summary=f.summary, detail=f.detail) for f in proposal.replaces],
        )
        for proposal in memory_proposals.open_proposals(db, user.id)
    ]


@router.post("/proposals/{fact_id}", response_model=AgentMemoryFactResponse | None)
def answer_memory_proposal(
    fact_id: int,
    payload: MemoryProposalAnswer,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Remember or drop a proposed entry, or merge or keep apart the facts of a proposed merge.

    Returns the fact now remembered, or ``null`` when nothing is.
    """
    try:
        return memory_proposals.answer(db, user.id, fact_id, accept=payload.accept, summary=payload.summary)
    except MemoryFactNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory proposal not found") from exc


@router.get("/", response_model=list[AgentMemoryFactResponse])
def list_memory_facts(
    query: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    source: models.AgentMemorySource | None = Query(default=None, description="Only facts from this origin"),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """List or search memory facts for the authenticated user."""
    service = MemoryService(db)
    return service.list_facts(user.id, query=query, include_archived=include_archived, source=source, limit=limit)


@router.post("/", response_model=AgentMemoryFactResponse, status_code=status.HTTP_201_CREATED)
def create_memory_fact(
    payload: AgentMemoryFactCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Create a new user-authored memory fact."""
    service = MemoryService(db)
    try:
        return service.create_fact(
            user_id=user.id,
            summary=payload.summary,
            detail=payload.detail,
            source=models.AgentMemorySource.USER,
            user_stated=True,
            category=payload.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/compact/latest", response_model=AgentMemoryCompactionRunResponse | None)
def get_latest_compaction_run(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Return the user's most recent compaction run, if any."""
    service = MemoryService(db)
    return service.get_latest_compaction_run(user.id)


@router.post("/compact", response_model=AgentMemoryCompactionRunResponse, status_code=status.HTTP_202_ACCEPTED)
def compact_memory(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Start an on-demand background memory compaction run."""
    service = MemoryService(db)
    run, _created = service.start_compaction(user.id)
    return run


@router.patch("/{fact_id}", response_model=AgentMemoryFactResponse)
def update_memory_fact(
    fact_id: int,
    payload: AgentMemoryFactUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Edit the summary, detail and/or category of a memory fact owned by the authenticated user."""
    service = MemoryService(db)
    try:
        if payload.confirmed and payload.summary is None and payload.detail is None and payload.category is None:
            return service.confirm_fact(user_id=user.id, fact_id=fact_id)
        return service.update_fact(
            user_id=user.id,
            fact_id=fact_id,
            summary=payload.summary,
            detail=payload.detail,
            user_stated=True,
            category=payload.category,
        )
    except MemoryFactNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory fact not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.put("/{fact_id}/pin", response_model=AgentMemoryFactResponse)
def pin_memory_fact(
    fact_id: int,
    payload: AgentMemoryFactPin,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Pin a fact into the memory index injected into every prompt, hide it from the index, or reset (``null``)."""
    service = MemoryService(db)
    try:
        return service.set_pin(user_id=user.id, fact_id=fact_id, pin=payload.pin)
    except MemoryFactNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory fact not found") from exc


@router.delete("/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory_fact(
    fact_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Delete a memory fact owned by the authenticated user."""
    service = MemoryService(db)
    if not service.delete_fact(user_id=user.id, fact_id=fact_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory fact not found")
