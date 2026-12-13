from enum import StrEnum

from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

QUEUE_SCHEMA = "knowdom_queue"


class Readiness(StrEnum):
    READY = "ready"
    DATABASE_UNAVAILABLE = "database_unavailable"
    MIGRATION_REQUIRED = "migration_required"
    QUEUE_SCHEMA_MISSING = "queue_schema_missing"


def make_engine(
    url: str, *, readiness_probe: bool = False, hide_parameters: bool = False
) -> Engine:
    settings: dict[str, int | str] = {"connect_timeout": 2}
    if readiness_probe:
        settings["options"] = "-c statement_timeout=2000"
    return create_engine(
        make_url(url).set(drivername="postgresql+psycopg"),
        poolclass=NullPool,
        connect_args=settings,
        hide_parameters=hide_parameters,
    )


def database_readiness(engine: Engine, expected_heads: set[str]) -> Readiness:
    try:
        with engine.connect() as connection:
            migration = MigrationContext.configure(
                connection, opts={"version_table_schema": "public"}
            )
            if set(migration.get_current_heads()) != expected_heads:
                return Readiness.MIGRATION_REQUIRED
            inspector = inspect(connection)
            if not all(
                inspector.has_table(table, schema=QUEUE_SCHEMA)
                for table in ("procrastinate_jobs", "procrastinate_workers")
            ):
                return Readiness.QUEUE_SCHEMA_MISSING
    except SQLAlchemyError:
        return Readiness.DATABASE_UNAVAILABLE
    return Readiness.READY


def lock_migrations(connection: Connection) -> None:
    connection.execute(text("SELECT pg_advisory_xact_lock(190002)"))
