"""Backups of the data directory: writing, checking, encrypting, keeping and restoring (services/backup_service.py)."""

import sqlite3
import tarfile
from datetime import datetime, timedelta

import pytest
from typer.testing import CliRunner

from janus import config, runtime, status_service
from janus.cli_db import db_app
from janus.services import backup_service
from janus.services.backup_service import BackupError
from janus.time_utils import utcnow

NOW = datetime(2027, 1, 1, 3, 0, 0)


@pytest.fixture
def instance(tmp_path, monkeypatch):
    """A data directory with a database, a key, an image and files that must stay out."""
    data = tmp_path / "data"
    (data / "images").mkdir(parents=True)
    database = data / "janus.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE notes (text TEXT)")
        connection.execute("INSERT INTO notes VALUES ('kept')")
    (data / ".janus_key").write_text("the-key")
    (data / "images" / "owl.png").write_bytes(b"png")
    (data / "janus.log").write_text("noise")
    (data / "janus.pre-release.db").write_text("old snapshot")
    settings_file = tmp_path / "config" / "settings.toml"
    settings_file.parent.mkdir()
    settings_file.write_text('base_url = "https://janus.example"\n')
    monkeypatch.setattr(config.settings, "database_url", f"sqlite:///{database}")
    monkeypatch.setattr(config.settings, "fernet_key_path", data / ".janus_key")
    monkeypatch.setattr(config.settings, "image_storage_dir", data / "images")
    monkeypatch.setattr(config.settings, "backup_enabled", True)
    monkeypatch.setattr(config.settings, "backup_dir", None)
    monkeypatch.setattr(config.settings, "backup_keep", 14)
    monkeypatch.setattr(config.settings, "backup_passphrase", None)
    monkeypatch.setattr(config, "get_config_file_path", lambda: settings_file)
    monkeypatch.setattr(backup_service, "_last_attempt", None)
    monkeypatch.setattr(backup_service, "_last_error", None)
    return data


def _notes(database):
    with sqlite3.connect(database) as connection:
        return [row[0] for row in connection.execute("SELECT text FROM notes")]


def test_a_backup_holds_the_data_directory_and_leaves_out_what_is_not_data(instance):
    """Database, key, images and settings are in; logs, snapshots, write-ahead files and older backups are not."""
    backup_service.create(NOW - timedelta(days=1))
    info = backup_service.create(NOW)

    assert info.path.parent == instance / "backups"
    assert info.created_at == NOW
    assert not info.encrypted
    assert info.path.stat().st_mode & 0o077 == 0
    with tarfile.open(info.path) as archive:
        names = set(archive.getnames())
    assert names == {"data/janus.db", "data/.janus_key", "data/images/owl.png", "_config/settings.toml"}


def test_a_backup_taken_while_the_database_is_written_to_is_consistent(instance):
    """The copy comes from SQLite's backup, so an open write transaction is simply not in it."""
    writer = sqlite3.connect(instance / "janus.db")
    writer.execute("BEGIN IMMEDIATE")
    writer.execute("INSERT INTO notes VALUES ('not committed')")
    try:
        info = backup_service.create(NOW)
    finally:
        writer.rollback()
        writer.close()

    assert backup_service.verify(info.path) == 1


def test_an_encrypted_backup_opens_only_with_its_passphrase(instance, monkeypatch):
    """With a passphrase the file is no tar any more and a wrong passphrase is refused."""
    monkeypatch.setattr(config.settings, "backup_passphrase", "correct horse")
    monkeypatch.setattr(backup_service, "CHUNK", 64)  # several chunks
    info = backup_service.create(NOW)

    assert info.encrypted and info.path.name.endswith(".tar.gz.enc")
    assert not tarfile.is_tarfile(info.path)
    assert b"the-key" not in info.path.read_bytes()
    assert backup_service.verify(info.path) == 1

    monkeypatch.setattr(config.settings, "backup_passphrase", "wrong")
    with pytest.raises(BackupError, match="passphrase"):
        backup_service.verify(info.path)
    monkeypatch.setattr(config.settings, "backup_passphrase", None)
    with pytest.raises(BackupError, match="encrypted"):
        backup_service.verify(info.path)


def test_only_the_newest_backups_are_kept(instance, monkeypatch):
    """`backup_keep` bounds the directory."""
    monkeypatch.setattr(config.settings, "backup_keep", 2)
    for day in range(4):
        backup_service.create(NOW + timedelta(days=day))

    assert [info.created_at for info in backup_service.list_backups()] == [
        NOW + timedelta(days=3),
        NOW + timedelta(days=2),
    ]


def test_a_damaged_backup_is_not_kept_and_not_accepted(instance, monkeypatch):
    """A backup that does not open never replaces a good one, and `verify` says why."""
    good = backup_service.create(NOW)
    with monkeypatch.context() as patch:
        patch.setattr(backup_service, "_check_database", lambda path: (_ for _ in ()).throw(BackupError("damaged")))
        with pytest.raises(BackupError, match="damaged"):
            backup_service.create(NOW + timedelta(days=1))
    assert [info.path for info in backup_service.list_backups()] == [good.path]
    assert not list((instance / "backups").glob(".*"))

    broken = instance / "backups" / "janus-backup-20270105-030000.tar.gz"
    broken.write_bytes(b"not a backup")
    with pytest.raises(BackupError, match="cannot be read"):
        backup_service.verify(broken)


def test_the_check_unpacks_on_the_disk_of_the_data_and_never_into_a_backup(instance, monkeypatch):
    """Where /tmp is memory, unpacking all data there could use up the server's memory limit."""
    leftover = instance / ".janus-verify-cut-off" / "content"
    leftover.mkdir(parents=True)
    (leftover / "janus.db").write_text("copy")
    used = []
    check = backup_service._check_database
    monkeypatch.setattr(backup_service, "_check_database", lambda path: used.append(path) or check(path))

    info = backup_service.create(NOW)

    assert [path.is_relative_to(instance) for path in used] == [True]
    assert [path.name for path in instance.glob(".janus-verify-*")] == [".janus-verify-cut-off"]
    with tarfile.open(info.path) as archive:
        assert not [name for name in archive.getnames() if "verify" in name]


def test_restore_brings_the_data_back_and_keeps_what_was_there(instance):
    """After a restore the database reads as it did at the backup; the replaced directory and the backups stay."""
    info = backup_service.create(NOW)
    with sqlite3.connect(instance / "janus.db") as connection:
        connection.execute("INSERT INTO notes VALUES ('written after the backup')")
    (instance / ".janus_key").write_text("another key")

    previous = backup_service.restore(info.path)

    assert _notes(instance / "janus.db") == ["kept"]
    assert (instance / ".janus_key").read_text() == "the-key"
    assert (instance / ".janus_key").stat().st_mode & 0o077 == 0
    assert (instance / "images" / "owl.png").read_bytes() == b"png"
    assert (instance / "restored-extras" / "config" / "settings.toml").is_file()
    assert _notes(previous / "janus.db") == ["kept", "written after the backup"]
    assert [kept.path for kept in backup_service.list_backups()] == [info.path]


def test_the_scheduler_writes_one_backup_a_day_and_retries_a_failure_after_an_hour(instance, monkeypatch):
    """`run_due` starts a backup when the newest is a day old, and does not hammer a failing one."""
    backup_service.run_due(NOW).join()
    assert len(backup_service.list_backups()) == 1
    monkeypatch.setattr(backup_service, "_last_attempt", None)
    assert backup_service.run_due(NOW + timedelta(hours=23)) is None

    reported = []
    monkeypatch.setattr(backup_service, "_report_failure", lambda: reported.append(1))
    monkeypatch.setattr(backup_service, "create", lambda moment: (_ for _ in ()).throw(OSError("disk full")))
    backup_service.run_due(NOW + timedelta(hours=25)).join()
    assert backup_service.status(NOW + timedelta(hours=25))["last_error"] == "OSError"
    assert backup_service.run_due(NOW + timedelta(hours=25, minutes=30)) is None
    backup_service.run_due(NOW + timedelta(hours=27)).join()
    assert reported == [1]  # told once, not on every attempt

    monkeypatch.setattr(config.settings, "backup_enabled", False)
    monkeypatch.setattr(backup_service, "_last_attempt", None)
    assert backup_service.run_due(NOW + timedelta(days=9)) is None


def test_the_status_names_the_backup_and_the_size_of_the_database(instance, monkeypatch):
    """The status component says what exists, flags an overdue or failed backup, and is absent without a file."""
    assert "first backup" in status_service._backup_component_status(NOW)["message"]  # noqa: SLF001
    backup_service.create(NOW)

    fresh = status_service._backup_component_status(NOW + timedelta(hours=1))  # noqa: SLF001
    assert fresh["status"] == status_service.STATUS_OPERATIONAL
    assert (
        "1 kept" in fresh["message"] and "not encrypted" in fresh["message"] and "The database is" in fresh["message"]
    )
    late = status_service._backup_component_status(NOW + timedelta(days=3))  # noqa: SLF001
    assert late["status"] == status_service.STATUS_DEGRADED and "overdue" in late["message"]

    monkeypatch.setattr(backup_service, "_last_error", "OSError")
    assert "failed (OSError)" in status_service._backup_component_status(NOW)["message"]  # noqa: SLF001
    monkeypatch.setattr(config.settings, "database_url", "sqlite://")
    assert status_service._backup_component_status(NOW) is None  # noqa: SLF001


def test_the_cli_writes_checks_lists_and_restores(instance, tmp_path, monkeypatch):
    """`janus db backup`, `backups`, `verify` and `restore`; restore refuses while Janus runs."""
    monkeypatch.setattr(config.settings, "log_file_path", tmp_path / "state" / "janus.log")
    (tmp_path / "state").mkdir()
    runner = CliRunner()

    written = runner.invoke(db_app, ["backup"])
    assert written.exit_code == 0 and "Backup written" in written.output
    [info] = backup_service.list_backups()
    assert str(info.path) in runner.invoke(db_app, ["backups"]).output
    assert "intact" in runner.invoke(db_app, ["verify", str(info.path)]).output

    held = runtime.SingleInstanceLock(runtime.get_instance_lock_path())
    held.acquire()
    try:
        refused = runner.invoke(db_app, ["restore", str(info.path), "--yes"])
    finally:
        held.release()
    assert refused.exit_code == 1 and "Janus is running" in refused.output

    (instance / ".janus_key").write_text("changed")
    restored = runner.invoke(db_app, ["restore", str(info.path), "--yes"])
    assert restored.exit_code == 0 and "Restored" in restored.output
    assert (instance / ".janus_key").read_text() == "the-key"


def test_a_key_kept_outside_the_data_directory_is_in_the_backup_and_comes_back(instance, tmp_path, monkeypatch):
    """Without the key a backup cannot read the stored credentials, wherever the key lives."""
    key = tmp_path / "secrets" / "janus.key"
    key.parent.mkdir()
    key.write_text("the-outside-key")
    (instance / ".janus_key").unlink()
    monkeypatch.setattr(config.settings, "fernet_key_path", key)

    info = backup_service.create(NOW)
    backup_service.restore(info.path)

    restored = instance / "restored-extras" / "config" / "janus_key"
    assert restored.read_text() == "the-outside-key"
    assert restored.stat().st_mode & 0o077 == 0
    assert key.read_text() == "the-outside-key"


def test_a_relative_backup_directory_inside_the_data_directory_is_left_out(instance, monkeypatch):
    """Older backups never end up inside a new one, however `backup_dir` is written."""
    monkeypatch.chdir(instance)
    monkeypatch.setattr(config.settings, "backup_dir", "snapshots/backups")

    first = backup_service.create(NOW - timedelta(days=1))
    second = backup_service.create(NOW)

    assert first.path.parent == instance / "snapshots" / "backups"
    with tarfile.open(second.path) as archive:
        assert not [name for name in archive.getnames() if "janus-backup-" in name]


def test_restore_keeps_the_backups_of_a_nested_backup_directory(instance, monkeypatch):
    """The backups move back even when their directory's parent is not part of the restored data."""
    monkeypatch.setattr(config.settings, "backup_dir", str(instance / "snapshots" / "backups"))
    info = backup_service.create(NOW)

    backup_service.restore(info.path)

    assert _notes(instance / "janus.db") == ["kept"]
    assert [kept.path for kept in backup_service.list_backups()] == [info.path]


def test_the_scheduler_and_the_status_work_on_the_real_clock_once_a_backup_exists(instance, monkeypatch):
    """The clock has a zone and a backup's time has none: with one backup written, every later tick failed."""
    backup_service.run_due().join()
    assert len(backup_service.list_backups()) == 1
    monkeypatch.setattr(backup_service, "_last_attempt", None)

    assert backup_service.run_due() is None  # not due again, and no error
    assert backup_service.status()["overdue"] is False
    later = utcnow() + timedelta(hours=25)
    assert later.tzinfo is not None
    backup_service.run_due(later).join()
    assert len(backup_service.list_backups()) == 2
