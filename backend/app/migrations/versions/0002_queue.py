"""Install the locked Procrastinate schema in its own namespace."""

from hashlib import sha256

from alembic import op
from procrastinate.schema import SchemaManager
from sqlalchemy.schema import CreateSchema, DropSchema

from app.repositories.database import QUEUE_SCHEMA

revision = "0002_queue"
down_revision = "0001_baseline"
SCHEMA_HASH = "224a8d0fcaf5ff862aa7d9149169a1733687cf90a3b2494c630ae6d7a500e98b"


def upgrade() -> None:
    schema = SchemaManager.get_schema()
    if sha256(schema.encode()).hexdigest() != SCHEMA_HASH:
        raise RuntimeError("Procrastinate's baseline SQL changed; preserve the original revision.")

    connection = op.get_bind()
    connection.execute(CreateSchema(QUEUE_SCHEMA))
    connection.exec_driver_sql(f"SET LOCAL search_path TO {QUEUE_SCHEMA}")
    connection.exec_driver_sql(schema, execution_options={"no_parameters": True})


def downgrade() -> None:
    op.get_bind().execute(DropSchema(QUEUE_SCHEMA, cascade=True))
