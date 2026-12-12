"""Alembic environment configuration."""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from janus import config as janus_config
from janus import database, models

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Override URL from settings when alembic CLI is used directly (i.e. no URL was explicitly
# injected via set_main_option). This honours DATABASE_URL from the environment/.env file.
_INI_DEFAULT = "sqlite:///./janus.db"
if config.get_main_option("sqlalchemy.url") == _INI_DEFAULT:
    config.set_main_option("sqlalchemy.url", janus_config.settings.database_url)

# Interpret the config file for Python logging.
# This line sets up loggers basically.
#
# fileConfig()'s disable_existing_loggers defaults to True, which would permanently
# disable every already-created logger not listed in alembic.ini's [loggers] section
# (e.g. every `janus.*` module logger) for the rest of the process — including a
# normal app-startup schema upgrade, not just tests. Keep existing loggers enabled.
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = models.database.Base.metadata

#: Runtime-managed SQLite FTS5 keyword tables (and their shadow tables) that
#: ``janus.services.vector_index`` creates on demand (JAN-241); autogenerate
#: must not propose dropping them.
_RUNTIME_TABLE_PREFIX = "knowledge_fts_"


def include_name(name, type_, parent_names) -> bool:
    """Excludes runtime-managed tables from autogenerate comparisons."""
    return not (type_ == "table" and name and name.startswith(_RUNTIME_TABLE_PREFIX))


# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = database.pin_postgres_driver(config.get_main_option("sqlalchemy.url"))
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = database.pin_postgres_driver(section["sqlalchemy.url"])
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_name=include_name)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
