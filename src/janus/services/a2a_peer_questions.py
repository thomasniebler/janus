"""Answer tiers for A2A peer questions, and the owner's approval of anything above a peer's automatic tier.

A peer's question runs as a read-only delegated task whose model answers with one JSON object
(``{"has_context": bool, "pointer": str, "answer": str}``, see ``delegation_runtime._PEER_GUIDANCE``).
The tiers, lowest first:

* ``existence``: whether this instance has context at all (``has_context``), a validated boolean;
* ``pointer``: which of the shared tools found it, taken from the run's own record of the tools it called
  (:func:`sources_of`), never from text the model wrote: the question is the peer's, so anything the model
  writes could be steered to carry the owner's data;
* ``full``: the free-text ``answer``, and the model's own one-line ``pointer``.

The low tiers still carry a little: one bit, and which tools ran. The per-peer daily question limit
(``a2a_peer_service.MAX_QUESTIONS_PER_PEER_PER_DAY``) bounds how much a peer can learn that way.

A peer's ``auto_tier`` (``none`` … ``full``) is the highest tier it gets without the owner; whatever the run
produced above it becomes a ``draft`` that waits in the owner's action inbox to be approved (optionally edited)
or declined, and expires after :data:`QUESTION_TTL`. Output that is not the expected JSON is treated as free
text, so it never passes below ``full``. Nothing is pushed: the peer polls its task, and every read of a
question settles it first (:func:`refresh`), so no sweeper is needed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from janus import event_logger, models

TIERS = ("none", "existence", "pointer", "full")
_RANK = {tier: rank for rank, tier in enumerate(TIERS)}
QUESTION_TTL = timedelta(days=7)
POINTER_MAX_CHARS = 200
MAX_ANSWER_CHARS = 20_000

WORKING = "working"
AWAITING = "awaiting_approval"
ANSWERED = "answered"
DECLINED = "declined"
EXPIRED = "expired"
FAILED = "failed"
STATUSES = (WORKING, AWAITING, ANSWERED, DECLINED, EXPIRED, FAILED)
_SOURCE = "A2APeers"
#: The run ended without an answer, or the user deleted it before it started.
_UNANSWERED = (models.RuntimeDelegationStatus.FAILED.value, models.RuntimeDelegationStatus.CANCELLED.value)


class QuestionError(ValueError):
    """A decision that cannot be taken (the question is not waiting, or the answer is unusable)."""


@dataclass(frozen=True)
class RunOutput:
    """What a peer run produced, parsed; ``parsed`` is false when the model did not answer in the format."""

    has_context: bool | None
    pointer: str | None
    answer: str | None
    parsed: bool


@dataclass(frozen=True)
class PeerView:
    """What the asking peer may see of a question: an A2A state, the text, and whether it waits for a person."""

    state: str
    text: str
    awaiting_approval: bool = False


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def tier_at_least(tier: str, wanted: str) -> bool:
    """Whether ``tier`` includes ``wanted`` (unknown tiers include nothing)."""
    return _RANK.get(tier, 0) >= _RANK[wanted]


def validate_tier(tier: str) -> str:
    """Return ``tier`` or raise :class:`QuestionError`."""
    if tier not in _RANK:
        raise QuestionError(f"unknown answer tier {tier!r}; use one of {', '.join(TIERS)}")
    return tier


def _clean_pointer(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    line = " ".join(value.split())
    return line[:POINTER_MAX_CHARS] or None


def parse_run_output(text: str) -> RunOutput:
    """Parse the run's JSON reply; anything else is kept whole as free text."""
    raw = (text or "").strip()
    candidate = raw
    if not candidate.startswith("{"):
        start, end = raw.find("{"), raw.rfind("}")
        candidate = raw[start : end + 1] if 0 <= start < end else ""
    try:
        data = json.loads(candidate) if candidate else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("has_context"), bool):
        return RunOutput(has_context=None, pointer=None, answer=raw or None, parsed=False)
    answer = data.get("answer")
    return RunOutput(
        has_context=data["has_context"],
        pointer=_clean_pointer(data.get("pointer")),
        answer=answer.strip() if isinstance(answer, str) and answer.strip() else None,
        parsed=True,
    )


def _render_low_tiers(has_context: bool | None, pointer: str | None, tier: str) -> list[str]:
    lines = []
    if has_context is not None and tier_at_least(tier, "existence"):
        lines.append("Has context: yes." if has_context else "Has context: no.")
    if pointer and has_context is not False and tier_at_least(tier, "pointer"):
        lines.append(pointer)
    return lines


def create(
    db: Session, peer: models.A2APeer, delegation_id: str, question: str, *, remote_id: str | None = None
) -> models.A2APeerQuestion:
    """Record a new question with the peer's tier at the time of asking (the caller commits)."""
    row = models.A2APeerQuestion(
        user_id=peer.user_id,
        peer_id=peer.id,
        delegation_id=delegation_id,
        question=question,
        remote_id=remote_id,
        auto_tier=validate_tier(peer.auto_tier or "pointer"),
        status=WORKING,
        expires_at=_now() + QUESTION_TTL,
    )
    db.add(row)
    return row


def sources_of(result: str) -> str | None:
    """The tools a run actually called, from the audit header Janus wrote (not from the model's reply)."""
    for line in (result or "").split("\n\n", 1)[0].splitlines():
        if line.startswith("Tools invoked:"):
            names = [name.strip() for name in line.removeprefix("Tools invoked:").split(",")]
            names = [name for name in names if name and name != "none"]
            return ("Found with: " + ", ".join(dict.fromkeys(names)))[:POINTER_MAX_CHARS] if names else None
    return None


def _settle(question: models.A2APeerQuestion, output: RunOutput, sources: str | None) -> None:
    """Split a finished run's output into what the tier lets through and a draft for the owner.

    ``question.pointer`` is the sources line, never the model's text; the model's own pointer joins the draft.
    """
    tier = question.auto_tier
    question.has_context = output.has_context
    question.pointer = sources if output.has_context else None
    above: list[str] = []
    if output.parsed and not tier_at_least(tier, "existence") and output.has_context is not None:
        above.append("Has context: yes." if output.has_context else "Has context: no.")
    if question.pointer and not tier_at_least(tier, "pointer"):
        above.append(question.pointer)
    if output.pointer and output.has_context is not False and not tier_at_least(tier, "full"):
        above.append(f"Where: {output.pointer}")
    if output.answer and not tier_at_least(tier, "full"):
        above.append(output.answer)
    if above:
        question.status = AWAITING
        question.draft = "\n\n".join(above)[:MAX_ANSWER_CHARS]
    else:
        question.status = ANSWERED
        # At the full tier the model's own "where" line may stand in for a missing answer.
        own_pointer = f"Where: {output.pointer}" if output.pointer and output.has_context is not False else None
        answer = output.answer or (own_pointer if tier_at_least(tier, "full") else None)
        question.answer = answer[:MAX_ANSWER_CHARS] if answer else None
        question.decided_at = _now()


def refresh(db: Session, question: models.A2APeerQuestion, *, now: datetime | None = None) -> models.A2APeerQuestion:
    """Settle a question whose run finished, and expire one that waited too long (the caller commits)."""
    moment = now or _now()
    if question.status == WORKING:
        record = (
            db.query(models.RuntimeDelegation)
            .filter(
                models.RuntimeDelegation.delegation_id == question.delegation_id,
                models.RuntimeDelegation.user_id == question.user_id,
            )
            .first()
        )
        if record is None or record.status in _UNANSWERED:
            question.status = FAILED
            question.decided_at = moment
        elif record.status == models.RuntimeDelegationStatus.COMPLETED.value:
            from janus.services.a2a_peer_service import answer_text  # lazy: that module imports this one

            _settle(question, parse_run_output(answer_text(record)), sources_of(record.result or ""))
    if question.status == AWAITING and question.expires_at < moment:
        question.status = EXPIRED
        question.draft = None
        question.decided_at = moment
    db.flush()
    return question


def peer_view(question: models.A2APeerQuestion) -> PeerView:
    """What the asking peer may see now. Drafts and the owner's notes never leave the instance."""
    low = _render_low_tiers(question.has_context, question.pointer, question.auto_tier)
    if question.status == WORKING:
        return PeerView("working", "Working on it.")
    if question.status == AWAITING:
        return PeerView("working", "\n".join(["Waiting for the owner's approval.", *low]), awaiting_approval=True)
    if question.status == ANSWERED:
        # Real answer text replaces the low tiers; without one, the low tiers are the answer.
        return PeerView("completed", question.answer or "\n".join(low) or "No answer.")
    if question.status == DECLINED:
        return PeerView("rejected", "\n".join(["The owner declined to share an answer.", *low]))
    if question.status == EXPIRED:
        return PeerView("rejected", "\n".join(["The question expired without the owner's approval.", *low]))
    return PeerView("failed", "The task could not be completed.")


def sent_text(question: models.A2APeerQuestion) -> str | None:
    """What has gone to the peer so far, exactly as it saw it (for the owner's log)."""
    if question.status in (ANSWERED, DECLINED, EXPIRED):
        return peer_view(question).text
    if question.status == AWAITING:
        return "\n".join(_render_low_tiers(question.has_context, question.pointer, question.auto_tier)) or None
    return None


def list_for_user(
    db: Session, user: models.User, *, status: str | None = None, limit: int = 50
) -> list[models.A2APeerQuestion]:
    """The owner's peer questions, newest first, each settled first."""
    query = db.query(models.A2APeerQuestion).filter(models.A2APeerQuestion.user_id == user.id)
    if status is not None:
        # Filter before the limit (a running question may settle into ``status``), then again after settling.
        query = query.filter(models.A2APeerQuestion.status.in_({status, WORKING}))
    rows = query.order_by(models.A2APeerQuestion.id.desc()).limit(limit).all()
    for row in rows:
        refresh(db, row)
    return [row for row in rows if status is None or row.status == status]


def get_for_user(db: Session, user: models.User, question_id: int) -> models.A2APeerQuestion | None:
    """One of the owner's questions, settled, or ``None``."""
    row = (
        db.query(models.A2APeerQuestion)
        .filter(models.A2APeerQuestion.id == question_id, models.A2APeerQuestion.user_id == user.id)
        .first()
    )
    return refresh(db, row) if row is not None else None


def approve(db: Session, question: models.A2APeerQuestion, answer: str | None = None) -> models.A2APeerQuestion:
    """Send the draft, or the owner's edited text instead, to the peer (the caller commits)."""
    if question.status != AWAITING:
        raise QuestionError("this question is not waiting for approval")
    text = (answer if answer is not None else question.draft or "").strip()
    if not text:
        raise QuestionError("the answer is empty; decline instead")
    if len(text) > MAX_ANSWER_CHARS:
        raise QuestionError(f"the answer is longer than {MAX_ANSWER_CHARS} characters")
    question.answer = text
    question.status = ANSWERED
    question.decided_at = _now()
    db.flush()
    return question


def decline(db: Session, question: models.A2APeerQuestion) -> models.A2APeerQuestion:
    """Tell the peer the owner will not answer; the draft is dropped (the caller commits)."""
    if question.status != AWAITING:
        raise QuestionError("this question is not waiting for approval")
    question.status = DECLINED
    question.draft = None
    question.decided_at = _now()
    db.flush()
    return question


def audit_decision(question: models.A2APeerQuestion) -> None:
    """Log the owner's decision after the commit (the event logger has its own session)."""
    event_logger.log(
        models.EventType.INFO,
        _SOURCE,
        f"a2a_peer.{question.status}",
        {"peer_id": question.peer_id, "question_id": question.id},
        user_id=question.user_id,
    )


def awaiting_for_user(db: Session, user_id: int, limit: int) -> list[models.A2APeerQuestion]:
    """Questions waiting for the owner, newest first, for the action inbox (expired ones drop out)."""
    rows = (
        db.query(models.A2APeerQuestion)
        .filter(models.A2APeerQuestion.user_id == user_id, models.A2APeerQuestion.status.in_((WORKING, AWAITING)))
        .order_by(models.A2APeerQuestion.id.desc())
        .limit(limit * 2)
        .all()
    )
    for row in rows:
        refresh(db, row)
    return [row for row in rows if row.status == AWAITING][:limit]


def delete_for_peers(db: Session, user_id: int, peer_ids: list[int]) -> None:
    """Forget the questions of unpaired peers (the delegations go with ``a2a_peer_service``)."""
    if peer_ids:
        db.query(models.A2APeerQuestion).filter(
            models.A2APeerQuestion.user_id == user_id, models.A2APeerQuestion.peer_id.in_(peer_ids)
        ).delete(synchronize_session=False)


__all__ = [
    "AWAITING",
    "QUESTION_TTL",
    "STATUSES",
    "TIERS",
    "PeerView",
    "QuestionError",
    "RunOutput",
    "approve",
    "audit_decision",
    "awaiting_for_user",
    "create",
    "decline",
    "delete_for_peers",
    "get_for_user",
    "list_for_user",
    "parse_run_output",
    "peer_view",
    "refresh",
    "sent_text",
    "sources_of",
    "tier_at_least",
    "validate_tier",
]
