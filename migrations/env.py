"""Alembic settings: which tables to track and which database to change.

Development database:  python -m alembic upgrade head
Test database:         python -m alembic -x db=test upgrade head
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def get_url():
    choice = context.get_x_argument(as_dictionary=True).get("db", "dev")
    if choice == "dev":
        return settings.database_url
    if choice == "test":
        if not settings.test_database_url:
            raise RuntimeError("TEST_DATABASE_URL is missing in .env")
        return settings.test_database_url
    raise RuntimeError("Use -x db=dev or -x db=test")


def run_migrations_offline():
    """Print the SQL instead of running it (used with --sql)."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Connect to the database and run the migrations."""
    engine = create_engine(get_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
