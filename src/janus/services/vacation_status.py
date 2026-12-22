"""Vacation mode as the settings page and the Dashboard show it."""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import models
from janus.config import settings
from janus.schemas import vacation as schemas
from janus.services import secretary_service, vacation_collect, vacation_digest, vacation_service


def _info(period: models.VacationPeriod) -> schemas.VacationPeriodInfo:
    now = vacation_service.naive_now()
    phase: schemas.VacationPhase
    if period.status == vacation_service.PROPOSED:
        phase = "proposed"
    elif period.ends_at <= now:
        phase = "preparing_digest"
    else:
        phase = "active" if period.starts_at <= now else "planned"
    return schemas.VacationPeriodInfo(
        id=period.id,
        phase=phase,
        title=period.title,
        start_date=period.start_date,
        end_date=period.end_date,
        timezone=period.timezone,
        starts_at=period.starts_at,
        ends_at=period.ends_at,
    )


def _alerts_problem(db: Session, user_id: int):
    if not secretary_service.whatsapp_alerts_ready(db, user_id):
        return "whatsapp"
    if not settings.runtime_trigger_worker_enabled:
        return "worker"
    # Imported lazily: the definition service asks vacation_service what is paused.
    from janus import trigger_definition_service as definitions

    watch = definitions.get_builtin_definition(db, user_id, vacation_service.WATCH_BUILTIN)
    return "disabled" if watch is not None and not watch.enabled else None


def get_status(db: Session, user: models.User) -> schemas.VacationStatus:
    """The current or next vacation, open proposals, what is held, and what keeps alerts or sources from working."""
    period = vacation_service.current_period(db, user.id)
    current = _info(period) if period is not None else None
    begun = period is not None and current is not None and current.phase != "planned"
    preference = secretary_service.get_preference(db, user.id)
    problem = _alerts_problem(db, user.id)
    unreadable = []
    if begun and period.teams_error:
        unreadable.append("teams")
    if begun and period.calendar_error:
        unreadable.append("calendar")
    return schemas.VacationStatus(
        current=current,
        proposals=[_info(proposal) for proposal in vacation_service.proposals(db, user.id)],
        held=schemas.VacationHeld(**vacation_digest.held_counts(db, user.id, period)) if begun else None,
        vip_senders=(preference.vacation_vip_senders if preference else None) or "",
        alerts_ready=problem is None,
        alerts_problem=problem,
        teams_available=vacation_collect.teams_available(user),
        unreadable=unreadable,
    )
