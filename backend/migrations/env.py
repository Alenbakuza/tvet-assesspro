"""Alembic environment. Migrations are plain SQL files (see migrations/sql) so the
schema stays reviewable against appendix 17.1 of the AssessPro specification."""
from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool

from assess.settings import get_settings


def run_migrations_online() -> None:
    url = get_settings().migration_database_url
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    context.configure(url=get_settings().migration_database_url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    run_migrations_online()
