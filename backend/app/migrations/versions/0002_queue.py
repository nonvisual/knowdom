"""Install the locked Procrastinate schema in its own namespace."""

from hashlib import sha256

from alembic import op

from app.repositories.queue_schema import (
    drop_queue_schema,
    install_queue_schema,
    vendor_queue_schema,
)

revision = "0002_queue"
down_revision = "0001_baseline"
SCHEMA_HASH = "224a8d0fcaf5ff862aa7d9149169a1733687cf90a3b2494c630ae6d7a500e98b"


def upgrade() -> None:
    schema = vendor_queue_schema()
    if sha256(schema.encode()).hexdigest() != SCHEMA_HASH:
        raise RuntimeError("Procrastinate's baseline SQL changed; preserve the original revision.")

    install_queue_schema(op.get_bind(), schema)


def downgrade() -> None:
    drop_queue_schema(op.get_bind())
