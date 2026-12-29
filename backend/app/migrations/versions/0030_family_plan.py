"""Preserve schedules and add confirmed family limits and recommendation state."""

import sqlalchemy as sa
from alembic import op

revision = "0030_family_plan"
down_revision = "0029_mission_slots"


def upgrade() -> None:
    op.add_column("practice_routines", sa.Column("limit_minutes", sa.Integer()), schema="public")
    op.add_column("practice_routines", sa.Column("used_through", sa.Date()), schema="public")
    op.add_column("practice_routines", sa.Column("plan_version", sa.BigInteger(), nullable=False, server_default="0"),
                  schema="public")
    op.create_check_constraint(
        "practice_routine_limit", "practice_routines", "limit_minutes BETWEEN minutes AND 1440",
        schema="public",
    )


def downgrade() -> None:
    routines = sa.table("practice_routines", sa.column("limit_minutes"), sa.column("used_through"), schema="public")
    if op.get_bind().scalar(sa.select(sa.exists().where(
        sa.or_(routines.c.limit_minutes.is_not(None), routines.c.used_through.is_not(None)),
    ))):
        raise RuntimeError("Cannot downgrade without losing accepted family plan settings.")
    op.drop_constraint("practice_routine_limit", "practice_routines", schema="public", type_="check")
    for column in ("plan_version", "used_through", "limit_minutes"):
        op.drop_column("practice_routines", column, schema="public")
