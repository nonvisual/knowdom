"""Expire optional active practice measurements independently of answers."""

import sqlalchemy as sa
from alembic import op

revision = "0014_active_time"
down_revision = "0013_mixed_practice"


def upgrade() -> None:
    op.add_column("mission_attempts", sa.Column("active_ms", sa.Integer()), schema="public")
    op.create_index(
        "timed_attempt_expiry", "mission_attempts", ["submitted_at"], schema="public",
        postgresql_where=sa.column("active_ms").is_not(None),
    )


def downgrade() -> None:
    op.drop_index("timed_attempt_expiry", table_name="mission_attempts", schema="public")
    op.drop_column("mission_attempts", "active_ms", schema="public")
