"""Backups of everything a Janus instance keeps on disk, and restoring them.

A backup is one file: a gzipped tar of the data directory, taken while Janus runs. Every SQLite file in it (the
main database, and any other, such as a messaging session) is copied with SQLite's online backup, so it is
consistent; everything else is copied as it is. ``settings.toml`` and an image directory outside the data directory
are added under their own names. Logs, older backups, write-ahead files and the pre-release snapshot stay out.

With ``backup_passphrase`` set the archive is encrypted (:data:`MAGIC`, a scrypt salt, then Fernet tokens of
:data:`CHUNK` bytes each, so a large database never has to fit in memory). Without it the file is a plain
``.tar.gz`` readable by its owner only; it holds the encryption key of the stored credentials, so it must be kept
as carefully as the data directory itself.

Only a SQLite instance is backed up here; a PostgreSQL database is dumped with its own tools.
"""

from __future__ import annotations

import base64
import logging
import os
import shutil
import sqlite3
import struct
import tarfile
import tempfile
import threading
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from janus import config, runtime
from janus.time_utils import utcnow

logger = logging.getLogger("janus")

MAGIC = b"JANUSBK1"
CHUNK = 4 * 1024 * 1024
PREFIX = "janus-backup-"
PLAIN_SUFFIX = ".tar.gz"
ENCRYPTED_SUFFIX = ".tar.gz.enc"
#: How often the scheduler makes one.
INTERVAL = timedelta(hours=24)
#: Names in the archive for what lives outside the data directory.
SETTINGS_MEMBER = "_config/settings.toml"
KEY_MEMBER = "_config/janus_key"
IMAGES_MEMBER = "_images"
DATA_MEMBER = "data"

_SQLITE_HEADER = b"SQLite format 3\x00"
_SKIPPED_SUFFIXES = ("-wal", "-shm", "-journal", ".log", ".lock")
_VERIFY_PREFIX = ".janus-verify-"
_SKIPPED_NAMES = frozenset({"janus.pre-release.db"})

_running = threading.Lock()
#: Why the last scheduled backup failed, until one succeeds.
_last_error: str | None = None
#: When the scheduler last started one; a failing backup is tried again after :data:`RETRY`, not on every poll.
_last_attempt: datetime | None = None
RETRY = timedelta(hours=1)


class BackupError(RuntimeError):
    """A backup could not be made, read or restored."""


@dataclass(frozen=True)
class BackupInfo:
    """One backup file."""

    path: Path
    created_at: datetime
    size_bytes: int
    encrypted: bool


def backup_dir() -> Path:
    """Where backups are written: ``backup_dir``, else ``backups`` in the data directory."""
    if config.settings.backup_dir:
        return Path(config.settings.backup_dir).expanduser().resolve()
    return data_dir() / "backups"


def data_dir() -> Path:
    """The directory that holds the database and the key files."""
    database_path = runtime.sqlite_database_path(config.settings.database_url)
    if database_path is None:
        raise BackupError("Only a SQLite instance can be backed up here; use pg_dump for PostgreSQL.")
    return database_path.parent.resolve()


def _is_sqlite(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return handle.read(len(_SQLITE_HEADER)) == _SQLITE_HEADER
    except OSError:
        return False


def _copy_sqlite(source: Path, target: Path) -> None:
    """A consistent copy of a database that may be written to right now."""
    with (
        closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)) as src,
        closing(sqlite3.connect(target)) as dst,
    ):
        src.backup(dst)


def _files(root: Path, skip: Path | None) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if skip is not None and path.is_relative_to(skip):
            continue
        if path.relative_to(root).parts[0].startswith(_VERIFY_PREFIX):  # a check that runs now, or was cut off
            continue
        if path.name in _SKIPPED_NAMES or path.name.endswith(_SKIPPED_SUFFIXES):
            continue
        yield path


def _add_tree(archive: tarfile.TarFile, root: Path, member: str, skip: Path | None, scratch: Path) -> None:
    for number, path in enumerate(_files(root, skip)):
        name = f"{member}/{path.relative_to(root).as_posix()}"
        if _is_sqlite(path):
            copy = scratch / f"db-{member.strip('_')}-{number}"
            _copy_sqlite(path, copy)
            archive.add(copy, arcname=name)
            copy.unlink()
        else:
            archive.add(path, arcname=name)


def _write_archive(target: Path) -> None:
    root = data_dir()
    destination = backup_dir()
    skip = destination if destination.is_relative_to(root) else None
    with (
        tempfile.TemporaryDirectory(prefix="janus-backup-", dir=destination) as scratch,
        tarfile.open(target, "w:gz") as archive,
    ):
        _add_tree(archive, root, DATA_MEMBER, skip, Path(scratch))
        settings_file = config.get_config_file_path()
        if settings_file.is_file():
            archive.add(settings_file, arcname=SETTINGS_MEMBER)
        images = Path(config.settings.image_storage_dir)
        key = Path(config.settings.fernet_key_path)
        if key.is_file() and not key.resolve().is_relative_to(root):
            archive.add(key, arcname=KEY_MEMBER)
        images = images.resolve()
        if images.is_dir() and not images.is_relative_to(root):
            _add_tree(archive, images, IMAGES_MEMBER, None, Path(scratch))


def _fernet(passphrase: str, salt: bytes) -> Fernet:
    key = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def _encrypt(source: Path, target: Path, passphrase: str) -> None:
    salt = os.urandom(16)
    fernet = _fernet(passphrase, salt)
    with source.open("rb") as plain, target.open("wb") as out:
        out.write(MAGIC + salt)
        while chunk := plain.read(CHUNK):
            token = fernet.encrypt(chunk)
            out.write(struct.pack(">I", len(token)) + token)


def _decrypt(source: IO[bytes], target: IO[bytes], passphrase: str) -> None:
    fernet = _fernet(passphrase, source.read(16))
    while header := source.read(4):
        (length,) = struct.unpack(">I", header)
        try:
            target.write(fernet.decrypt(source.read(length)))
        except InvalidToken as exc:
            raise BackupError("The passphrase does not open this backup, or the file is damaged.") from exc


def is_encrypted(path: Path) -> bool:
    """Whether ``path`` starts like an encrypted backup."""
    with path.open("rb") as handle:
        return handle.read(len(MAGIC)) == MAGIC


def create(now: datetime | None = None) -> BackupInfo:
    """Write a backup, check that it opens, and remove the oldest beyond ``backup_keep``."""
    moment = now or utcnow()
    destination = backup_dir()
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    passphrase = config.settings.backup_passphrase
    name = f"{PREFIX}{moment:%Y%m%d-%H%M%S}"
    final = destination / f"{name}{ENCRYPTED_SUFFIX if passphrase else PLAIN_SUFFIX}"
    partial = destination / f".{name}.partial"
    sealed = destination / f".{name}.sealed"
    try:
        partial.touch(mode=0o600)
        _write_archive(partial)
        ready = partial
        if passphrase:
            sealed.touch(mode=0o600)
            _encrypt(partial, sealed, passphrase)
            ready = sealed
        verify(ready)
        os.replace(ready, final)
    finally:
        partial.unlink(missing_ok=True)
        sealed.unlink(missing_ok=True)
    _remove_oldest(destination)
    return _info(final)


def _info(path: Path) -> BackupInfo:
    stamp = path.name.removeprefix(PREFIX).split(".", 1)[0]
    try:
        created_at = datetime.strptime(stamp, "%Y%m%d-%H%M%S")  # noqa: DTZ007 - naive UTC like every stored time
    except ValueError:
        created_at = datetime.fromtimestamp(path.stat().st_mtime, UTC).replace(tzinfo=None)
    return BackupInfo(
        path=path,
        created_at=created_at,
        size_bytes=path.stat().st_size,
        encrypted=path.name.endswith(ENCRYPTED_SUFFIX),
    )


def list_backups() -> list[BackupInfo]:
    """The backups in the backup directory, newest first."""
    try:
        destination = backup_dir()
    except BackupError:
        return []
    if not destination.is_dir():
        return []
    found = [
        _info(path) for path in destination.glob(f"{PREFIX}*") if path.name.endswith((PLAIN_SUFFIX, ENCRYPTED_SUFFIX))
    ]
    return sorted(found, key=lambda info: info.path.name, reverse=True)


def _remove_oldest(destination: Path) -> None:
    keep = config.settings.backup_keep
    for info in list_backups()[keep:]:
        if info.path.parent == destination:
            info.path.unlink(missing_ok=True)


def _open_plain(path: Path, scratch: Path) -> Path:
    """The plain ``.tar.gz`` of ``path``, decrypted into ``scratch`` when needed."""
    if not is_encrypted(path):
        return path
    passphrase = config.settings.backup_passphrase
    if not passphrase:
        raise BackupError("This backup is encrypted; set backup_passphrase to open it.")
    plain = scratch / "backup.tar.gz"
    with path.open("rb") as source, plain.open("wb") as target:
        source.read(len(MAGIC))
        _decrypt(source, target, passphrase)
    return plain


def _extract(path: Path, scratch: Path) -> Path:
    out = scratch / "content"
    out.mkdir()
    try:
        with tarfile.open(_open_plain(path, scratch), "r:gz") as archive:
            archive.extractall(out, filter="data")  # refuses links and paths that leave `out`
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise BackupError(f"The backup cannot be read: {exc}") from exc
    return out


def _check_database(path: Path) -> int:
    """Run SQLite's integrity check on ``path``; returns the number of tables."""
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as connection:
        verdict = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if verdict != "ok":
            raise BackupError(f"The database in the backup is damaged: {verdict}")
        return int(connection.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0])


def verify(path: Path) -> int:
    """Open a backup and check the database in it; returns its number of tables."""
    database_name = runtime.sqlite_database_path(config.settings.database_url)
    if database_name is None:
        raise BackupError("Only a SQLite instance can be backed up here; use pg_dump for PostgreSQL.")
    # Not the system's temporary directory: where that lives in memory, a copy of all data could use up the limit.
    # The data directory holds the same content unencrypted anyway; on a new machine it may not exist yet.
    root = data_dir()
    with tempfile.TemporaryDirectory(prefix=_VERIFY_PREFIX, dir=root if root.is_dir() else None) as scratch:
        content = _extract(path, Path(scratch))
        database = content / DATA_MEMBER / database_name.name
        if not database.is_file():
            raise BackupError(f"The backup holds no {database_name.name}.")
        tables = _check_database(database)
        if tables == 0:
            raise BackupError("The database in the backup is empty.")
        return tables


def restore(path: Path) -> Path:
    """Put a backup's data directory back; returns where the previous one was moved.

    Janus must not be running: the caller holds the instance lock. The data directory that was there is kept
    beside it, so a restore can be undone by hand. ``settings.toml``, and an encryption key or image directory kept
    outside the data directory, are not overwritten; they are left in ``restored-extras`` inside the data directory.
    """
    root = data_dir()
    verify(path)
    previous = root.with_name(f"{root.name}.before-restore-{utcnow():%Y%m%d-%H%M%S}")
    with tempfile.TemporaryDirectory(prefix="janus-restore-", dir=root.parent) as scratch:
        content = _extract(path, Path(scratch))
        restored = content / DATA_MEMBER
        extras = [content / "_config", content / IMAGES_MEMBER]
        if any(extra.exists() for extra in extras):
            (restored / "restored-extras").mkdir(exist_ok=True)
            for extra in extras:
                if extra.exists():
                    shutil.move(str(extra), str(restored / "restored-extras" / extra.name.strip("_")))
        backups = backup_dir()
        if root.exists():
            os.replace(root, previous)
        os.replace(restored, root)
        # The backups made so far stay with the instance, not with the data that was replaced.
        if backups.is_relative_to(root) and (kept := previous / backups.relative_to(root)).is_dir():
            backups.parent.mkdir(parents=True, exist_ok=True)
            os.replace(kept, backups)
    for key in (config.settings.fernet_key_path, root / "restored-extras" / "config" / Path(KEY_MEMBER).name):
        if Path(key).is_file():
            os.chmod(key, 0o600)
    return previous


def latest() -> BackupInfo | None:
    """The newest backup, if any."""
    backups = list_backups()
    return backups[0] if backups else None


def _stored_time(moment: datetime | None) -> datetime:
    """``moment`` (now when missing) as UTC without a zone, which is how a backup's time is kept."""
    value = moment or utcnow()
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def status(now: datetime | None = None) -> dict[str, object]:
    """What the status page shows: sizes, the newest backup and whether it is overdue."""
    moment = _stored_time(now)
    database_path = runtime.sqlite_database_path(config.settings.database_url)
    database_bytes = database_path.stat().st_size if database_path and database_path.is_file() else None
    newest = latest()
    enabled = config.settings.backup_enabled and database_path is not None
    overdue = enabled and newest is not None and moment - newest.created_at > INTERVAL * 2
    return {
        "enabled": enabled,
        "database_bytes": database_bytes,
        "last_backup_at": newest.created_at if newest else None,
        "last_backup_bytes": newest.size_bytes if newest else None,
        "encrypted": newest.encrypted if newest else bool(config.settings.backup_passphrase),
        "count": len(list_backups()),
        "overdue": bool(overdue),
        "last_error": _last_error,
        "directory": str(backup_dir()) if database_path is not None else None,
    }


def run_due(now: datetime | None = None) -> threading.Thread | None:
    """Start a backup on a daemon thread when the newest is older than :data:`INTERVAL`; ``None`` when not due."""
    if not config.settings.backup_enabled or runtime.sqlite_database_path(config.settings.database_url) is None:
        return None
    moment = _stored_time(now)
    newest = latest()
    if newest is not None and moment - newest.created_at < INTERVAL:
        return None
    global _last_attempt  # noqa: PLW0603 - one state per process
    if _last_attempt is not None and moment - _last_attempt < RETRY:
        return None
    if not _running.acquire(blocking=False):
        return None
    _last_attempt = moment

    def work() -> None:
        global _last_error  # noqa: PLW0603 - one state per process
        try:
            info = create(moment)
            _last_error = None
            logger.info("Backup written: %s (%s bytes)", info.path.name, info.size_bytes)
        except Exception as exc:
            logger.exception("The backup failed")
            first = _last_error is None
            # Only the kind of failure is kept for the status page; the log has the details.
            _last_error = type(exc).__name__
            if first:
                _report_failure()
        finally:
            _running.release()

    thread = threading.Thread(target=work, name="janus-backup", daemon=True)
    thread.start()
    return thread


def _report_failure() -> None:
    from janus import event_logger, models  # noqa: PLC0415 - keeps this module usable from the CLI without the app

    event_logger.log(models.EventType.ERROR, "Backup", "The nightly backup failed; see the log for the cause.")


__all__ = [
    "BackupError",
    "BackupInfo",
    "backup_dir",
    "create",
    "is_encrypted",
    "latest",
    "list_backups",
    "restore",
    "run_due",
    "status",
    "verify",
]
