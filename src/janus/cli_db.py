"""`janus db`: copy the database, back it up, check a backup and restore one."""

from pathlib import Path

import typer

from janus import runtime
from janus.config import settings
from janus.services import backup_service
from janus.services.backup_service import BackupError
from janus.services.database_copy_service import DatabaseCopyError, copy_database

db_app = typer.Typer(help="Manage the Janus database and its backups.")


@db_app.command("copy")
def copy_db(
    target: str = typer.Option(..., "--target", help="SQLAlchemy URL of the empty target database."),
    source: str = typer.Option(
        None, "--source", help="SQLAlchemy URL of the source database. Defaults to the configured DATABASE_URL."
    ),
):
    """Copy all Janus data into an empty database, e.g. from SQLite to PostgreSQL.

    Stop the Janus server first so the source does not change during the copy.
    """
    try:
        result = copy_database(
            source or settings.database_url,
            target,
            on_table=lambda table, rows: typer.echo(f"  {table}: {rows}"),
        )
    except DatabaseCopyError as exc:
        typer.secho(f"Failed: {exc}", fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.secho(
        f"Copied {result.total_rows} rows. Point DATABASE_URL at the target and keep the same Fernet key file.",
        fg=typer.colors.GREEN,
    )


def _fail(exc: Exception) -> typer.Exit:
    typer.secho(f"Failed: {exc}", fg=typer.colors.RED)
    return typer.Exit(1)


@db_app.command("backup")
def backup_db():
    """Write a backup of the data directory now. Works while Janus runs."""
    try:
        info = backup_service.create()
    except (BackupError, OSError) as exc:
        raise _fail(exc) from exc
    kind = "encrypted" if info.encrypted else "not encrypted"
    typer.secho(f"Backup written: {info.path} ({info.size_bytes} bytes, {kind}).", fg=typer.colors.GREEN)


@db_app.command("backups")
def list_db_backups():
    """List the backups in the backup directory, newest first."""
    for info in backup_service.list_backups():
        typer.echo(f"{info.created_at:%Y-%m-%d %H:%M} UTC  {info.size_bytes:>12}  {info.path}")


@db_app.command("verify")
def verify_db_backup(path: Path = typer.Argument(..., exists=True, dir_okay=False, help="The backup file.")):
    """Open a backup and run the database's integrity check."""
    try:
        tables = backup_service.verify(path)
    except (BackupError, OSError) as exc:
        raise _fail(exc) from exc
    typer.secho(f"The backup opens and its database is intact ({tables} tables).", fg=typer.colors.GREEN)


@db_app.command("restore")
def restore_db(
    path: Path = typer.Argument(..., exists=True, dir_okay=False, help="The backup file."),
    yes: bool = typer.Option(False, "--yes", help="Do not ask before replacing the data directory."),
):
    """Replace the data directory with a backup. Stop Janus first; the current data is kept beside it."""
    if not yes:
        typer.confirm(f"Replace {backup_service.data_dir()} with the content of {path.name}?", abort=True)
    lock = runtime.SingleInstanceLock(runtime.get_instance_lock_path())
    try:
        lock.acquire()
    except RuntimeError as exc:
        raise _fail(RuntimeError("Janus is running. Stop it before restoring.")) from exc
    try:
        previous = backup_service.restore(path.resolve())
    except (BackupError, OSError) as exc:
        raise _fail(exc) from exc
    finally:
        lock.release()
    typer.secho(f"Restored. The data that was there is in {previous}.", fg=typer.colors.GREEN)
    typer.echo("Start the release that matches the backup; a newer one migrates the database again.")
