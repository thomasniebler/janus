"""The owner's Polar watch: the sign-in, and the sessions and nights read from it for their coaches.

Only what coaches use is stored, for :data:`KEEP_DAYS`, and all of it goes when the watch is disconnected. What a
coach makes of it is in :mod:`janus.services.coach_watch`.

See ``docs/docs/tech-spec/coaches.md``.
"""

from __future__ import annotations

import json
import logging
import secrets
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from janus import models, security
from janus.connectors import polar
from janus.connectors.polar import PolarError, PolarSignIn

logger = logging.getLogger(__name__)

#: The sports a coach can count, and what Polar calls them. ``other`` is everything else.
SPORTS: dict[str, frozenset[str]] = {
    "running": frozenset(
        {
            "RUNNING",
            "JOGGING",
            "ROAD_RUNNING",
            "TREADMILL_RUNNING",
            "TRACK_AND_FIELD_RUNNING",
            "CROSS_COUNTRY_RUNNING",
            "ULTRARUNNING_RUNNING",
        }
    ),
    "trail_running": frozenset({"TRAIL_RUNNING"}),
    "walking": frozenset({"WALKING", "NORDIC_WALKING", "HIKING", "RUCKING"}),
    "cycling": frozenset(
        {"CYCLING", "ROAD_BIKING", "MOUNTAIN_BIKING", "INDOOR_CYCLING", "SPINNING", "GRAVEL", "E_BIKE"}
    ),
    "swimming": frozenset({"SWIMMING", "POOL_SWIMMING", "OPEN_WATER_SWIMMING"}),
    "strength": frozenset(
        {"STRENGTH_TRAINING", "CORE", "CIRCUIT_TRAINING", "FUNCTIONAL_TRAINING", "KETTLEBELL", "CALISTHENICS"}
    ),
    "other": frozenset(),
}
DEFAULT_SPORTS = ["running", "trail_running"]

RUNS_EVERY = timedelta(minutes=10)
NIGHTS_EVERY = timedelta(hours=3)
RETRY_AFTER = timedelta(minutes=30)
#: Longer than the 30 days Polar lists, so a session the owner refused never comes back.
KEEP_DAYS = 60

_STATE_PREFIX = "polar:"


def sport_of(polar_name: str) -> str:
    """The sport a coach counts a session as."""
    return next((sport for sport, names in SPORTS.items() if polar_name in names), "other")


def connection_of(db: Session, user_id: int) -> models.WatchConnection | None:
    """The owner's watch, or ``None``."""
    return db.query(models.WatchConnection).filter(models.WatchConnection.user_id == user_id).first()


# --- connect and disconnect -----------------------------------------------------------------------------------


def begin_sign_in(db: Session, coach: models.Coach, redirect_uri: str) -> str:
    """Store a single-use state for connecting ``coach`` and return Polar's consent screen."""
    state = secrets.token_urlsafe(32)
    db.add(models.OAuthState(state=state, user_id=coach.user_id, payload=f"{_STATE_PREFIX}{coach.id}"))
    db.commit()
    return polar.authorize_url(state, redirect_uri)


def take_state(db: Session, state: str, *, not_before: datetime) -> tuple[int, int] | None:
    """The owner's and the coach's id behind a state, which is used up by this; ``None`` when it is unknown or old."""
    row = (
        db.query(models.OAuthState)
        .filter(models.OAuthState.state == state, models.OAuthState.created_at >= not_before)
        .filter(models.OAuthState.user_id.isnot(None), models.OAuthState.payload.startswith(_STATE_PREFIX))
        .first()
    )
    if row is None:
        return None
    taken = (row.user_id, int(row.payload.removeprefix(_STATE_PREFIX)))
    db.delete(row)
    db.commit()
    return taken


def finish_sign_in(db: Session, user_id: int, code: str, redirect_uri: str) -> None:
    """Exchange the callback's code and keep the sign-in, encrypted.

    Raises:
        PolarError: When Polar refuses or cannot be reached.
    """
    signed_in = polar.sign_in(code, redirect_uri)
    connection = connection_of(db, user_id)
    if connection is None:
        connection = models.WatchConnection(user_id=user_id)
        db.add(connection)
    elif connection.polar_user_id != signed_in.user_id:
        _delete_recordings(db, user_id)  # Another Polar account: its sessions are not the earlier ones.
    connection.polar_user_id = signed_in.user_id
    connection.credentials = security.security_service.encrypt(json.dumps({"access_token": signed_in.access_token}))
    connection.sync_error = connection.sync_due_at = connection.nights_synced_at = None
    db.commit()


def _signed_in(connection: models.WatchConnection) -> PolarSignIn:
    try:
        stored = json.loads(security.security_service.decrypt(connection.credentials))
    except ValueError as error:
        raise PolarError("The stored sign-in cannot be read. Connect Polar again.") from error
    return PolarSignIn(stored["access_token"], connection.polar_user_id)


def unregister(db: Session, user_id: int) -> None:
    """End Janus' access at Polar. What is stored here goes even when Polar does not answer."""
    connection = connection_of(db, user_id)
    if connection is None:
        return
    try:
        polar.unregister(_signed_in(connection))
    except PolarError as error:
        logger.warning("Janus could not be unregistered at Polar: %s", error)


def _delete_recordings(db: Session, user_id: int) -> None:
    for model in (models.WatchRun, models.WatchNight):
        db.query(model).filter(model.user_id == user_id).delete(synchronize_session=False)


def delete_old(db: Session, now: datetime) -> None:
    """Delete recordings past :data:`KEEP_DAYS`, whether or not Polar still answers or a coach is active."""
    oldest = now.date() - timedelta(days=KEEP_DAYS)
    for model in (models.WatchRun, models.WatchNight):
        rows = db.query(model).filter(model.day < oldest)
        if rows.first() is not None:  # Asked first, so that an ordinary poll takes no write lock.
            rows.delete(synchronize_session=False)
    db.commit()


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete the sign-in and everything read from the watch; no commit."""
    _delete_recordings(db, user_id)
    db.query(models.WatchConnection).filter(models.WatchConnection.user_id == user_id).delete(synchronize_session=False)


def disconnect(db: Session, user_id: int) -> None:
    """End the access at Polar and delete everything read from the watch."""
    unregister(db, user_id)
    delete_all_for_user(db, user_id)
    db.commit()


# --- reading the watch ----------------------------------------------------------------------------------------


def _store_runs(db: Session, user_id: int, found: list[polar.PolarExercise]) -> None:
    known = {row.polar_id: row for row in db.query(models.WatchRun).filter(models.WatchRun.user_id == user_id)}
    for exercise in found:
        row = known.get(exercise.id)
        if row is None:
            row = known[exercise.id] = models.WatchRun(user_id=user_id, polar_id=exercise.id)
            db.add(row)
        row.sport = sport_of(exercise.sport)
        row.day = exercise.started_at.date()
        row.started_at = exercise.started_at
        row.seconds = exercise.seconds
        row.metres = exercise.metres
        row.pulse = exercise.pulse


def _store_nights(db: Session, user_id: int, found: list[polar.PolarNight]) -> None:
    known = {row.day: row for row in db.query(models.WatchNight).filter(models.WatchNight.user_id == user_id)}
    for night in found:
        row = known.get(night.day)
        if row is None:
            row = known[night.day] = models.WatchNight(user_id=user_id, day=night.day)
            db.add(row)
        row.minutes = night.minutes
        row.score = night.score
        row.pulse = night.pulse


def _sync_nights(db: Session, connection: models.WatchConnection, token: str, now: datetime) -> None:
    """Read the nights now and then. A failure only means that the coach asks about sleep itself."""
    if connection.nights_synced_at is not None and now - connection.nights_synced_at < NIGHTS_EVERY:
        return
    try:
        found = polar.nights(token)
    except PolarError as error:
        logger.warning("The nights could not be read from Polar: %s", error)
        found = []
    _store_nights(db, connection.user_id, found)
    connection.nights_synced_at = now


def sync(db: Session, connection: models.WatchConnection, now: datetime) -> None:
    """Read new sessions and nights; a failure is kept in ``sync_error`` and retried later."""
    try:
        token = _signed_in(connection).access_token
        found = polar.exercises(token)
    except PolarError as error:
        connection.sync_error = str(error)[:300]
        connection.sync_due_at = now + RETRY_AFTER
        db.commit()
        return
    _store_runs(db, connection.user_id, found)
    # Kept before the second request, so that no write lock is held while Polar answers.
    connection.sync_error = None
    connection.synced_at = now
    connection.sync_due_at = now + RUNS_EVERY
    db.commit()
    _sync_nights(db, connection, token, now)
    db.commit()


def runs(db: Session, user_id: int, sports: list[str], start: date, end: date) -> dict[date, list[models.WatchRun]]:
    """The sessions of these sports from ``start`` to ``end``, by day, without those the owner refused."""
    rows = (
        db.query(models.WatchRun)
        .filter(models.WatchRun.user_id == user_id, models.WatchRun.is_refused.is_(False))
        .filter(models.WatchRun.sport.in_(sports), models.WatchRun.day >= start, models.WatchRun.day <= end)
        .order_by(models.WatchRun.started_at)
    )
    found: dict[date, list[models.WatchRun]] = {}
    for row in rows:
        found.setdefault(row.day, []).append(row)
    return found


def nights(db: Session, user_id: int, start: date, end: date) -> list[models.WatchNight]:
    """The nights that ended from ``start`` to ``end``."""
    rows = db.query(models.WatchNight).filter(models.WatchNight.user_id == user_id)
    return rows.filter(models.WatchNight.day >= start, models.WatchNight.day <= end).all()
