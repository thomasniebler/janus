"""SQLite lock tolerance for the threaded runtime (JAN-382)."""

import inspect
import sqlite3
import threading
from datetime import timedelta

import pytest
from sqlalchemy import text

from janus import database, llm_service, models, reminder_service, time_utils
from janus.api import emails
from janus.services.email_service import EmailService


@pytest.fixture
def on_disk_engine(tmp_path):
    """An engine for a real on-disk SQLite file built through the app's own factory."""
    engine = database.create_app_engine(f"sqlite:///{tmp_path / 'concurrency.db'}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE hits (id INTEGER PRIMARY KEY, worker INTEGER, n INTEGER)"))
    try:
        yield engine
    finally:
        engine.dispose()


def test_on_disk_sqlite_uses_wal_and_busy_timeout(on_disk_engine):
    """Every pooled connection is switched to WAL with the long busy timeout."""
    with on_disk_engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == database.SQLITE_BUSY_TIMEOUT_SECONDS * 1000
        assert conn.execute(text("PRAGMA synchronous")).scalar() == 1  # NORMAL


def test_in_memory_sqlite_is_left_alone():
    """In-memory databases cannot use WAL, so the pragmas are not attached."""
    engine = database.create_app_engine("sqlite://")
    try:
        with engine.connect() as conn:
            assert conn.execute(text("PRAGMA journal_mode")).scalar() == "memory"
    finally:
        engine.dispose()


def test_concurrent_writers_do_not_hit_database_is_locked(on_disk_engine):
    """Threads that write while others read (worker, chat, IMAP shape) all commit."""
    writers, writes_each = 6, 25
    errors: list[BaseException] = []
    stop_reading = threading.Event()

    def write(worker: int) -> None:
        try:
            for n in range(writes_each):
                with on_disk_engine.begin() as conn:
                    conn.execute(text("INSERT INTO hits (worker, n) VALUES (:w, :n)"), {"w": worker, "n": n})
        except BaseException as exc:  # noqa: BLE001 - the test reports any failure
            errors.append(exc)

    def read() -> None:
        try:
            while not stop_reading.is_set():
                with on_disk_engine.connect() as conn:
                    conn.execute(text("SELECT COUNT(*) FROM hits")).scalar()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    reader = threading.Thread(target=read)
    threads = [threading.Thread(target=write, args=(i,)) for i in range(writers)]
    reader.start()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    stop_reading.set()
    reader.join(timeout=10)

    assert errors == []
    with on_disk_engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM hits")).scalar() == writers * writes_each


@pytest.mark.parametrize("url", ["sqlite:///{tmp}/pool.db", "postgresql://user@localhost/janus"])
def test_the_pool_never_makes_a_caller_wait(url, tmp_path):
    """A capped pool can hang the server: see ``database._engine_kwargs``."""
    assert database._engine_kwargs(url.format(tmp=tmp_path))["max_overflow"] == -1


@pytest.fixture
def other_writer(file_database):
    """Writes on a connection of its own; fails at once when another write is still open."""

    def write() -> None:
        connection = sqlite3.connect(file_database.url.database, timeout=0)
        try:
            connection.execute("INSERT INTO events (event_type, source, message) VALUES ('INFO', 'Test', 'written')")
            connection.commit()
        finally:
            connection.close()

    return write


@pytest.fixture
def mail(other_writer, db):
    """A stored mail and its owner, on a database file."""
    user = models.User(username="owner", hashed_password="x")
    db.add(user)
    db.flush()
    account = models.EmailAccount(user_id=user.id, name="Mail", email="owner@example.com", is_active=True)
    db.add(account)
    db.flush()
    record = models.EmailRecord(
        account_id=account.id,
        message_id="<one@example.com>",
        subject="Dentist",
        sender="praxis@example.com",
        snippet="See you on Friday",
        priority=models.Priority.DIGEST,
        received_at=time_utils.utcnow(),
    )
    db.add(record)
    db.commit()
    return record


def test_a_reminder_from_a_mail_is_logged_with_no_write_open(mail, db, other_writer, monkeypatch):
    """The event log writes on its own connection; it used to wait 30 s for the reminder's, and so did all else."""
    logged = []

    def log(*args, **kwargs):
        other_writer()
        logged.append(args[1])

    monkeypatch.setattr(reminder_service.event_logger, "log", log)
    due_at = (time_utils.utcnow() + timedelta(days=2)).isoformat()
    candidate = {"kind": "event", "title": "Dentist", "due_at": due_at}
    [reminder] = reminder_service.ReminderService(db).persist_email_reminders(mail, [candidate])
    assert reminder.title == "Dentist"
    assert logged == ["ReminderService"]


def test_a_corrected_mail_asks_the_model_with_no_write_open(mail, db, other_writer, monkeypatch):
    """The model takes seconds; the correction is written after it answered."""

    class Model:
        def __init__(self):
            other_writer()  # as the real one, which logs which model it uses

        def classify_email(self, email_data, context):
            other_writer()
            return models.Priority.IMPORTANT, "It names a date.", models.ConfidenceLevel.HIGH

    monkeypatch.setattr(llm_service, "small_job_service", Model)
    owner = db.query(models.User).one()
    corrected = EmailService(db).update_email_priority_for_user(mail.id, models.Priority.IMPORTANT, owner)
    assert corrected.priority == models.Priority.IMPORTANT
    assert corrected.reasoning.startswith("Corrected by user. It names a date. Janus saved")


def test_correcting_a_mail_runs_off_the_event_loop():
    """It can ask the model, which would stop every other request if the endpoint ran on the loop."""
    assert not inspect.iscoroutinefunction(emails.update_priority)
