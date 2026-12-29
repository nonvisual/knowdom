"""Store a child's practice days and length when they differ from the default."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0026_practice_routine"
down_revision = "0025_mental_arithmetic"


def upgrade() -> None:
    # Compare to a canonical ISO weekday list: no gaps in validation for
    # duplicate, out-of-range, NULL or non-standard array elements/bounds.
    ordered = " || ".join(
        f"CASE WHEN {day} = ANY(weekdays) THEN ARRAY[{day}] ELSE ARRAY[]::integer[] END"
        for day in range(1, 8)
    )
    op.create_table(
        "practice_routines",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("weekdays", ARRAY(sa.Integer), nullable=False),
        sa.Column("minutes", sa.Integer, nullable=False),
        sa.CheckConstraint(f"cardinality(weekdays) > 0 AND weekdays = ({ordered})", name="practice_routine_weekdays"),
        sa.CheckConstraint("minutes IN (5, 10, 15)", name="practice_routine_minutes"),
        schema="public",
    )


def downgrade() -> None:
    routines = sa.table("practice_routines", sa.column("weekdays", ARRAY(sa.Integer)),
                        sa.column("minutes", sa.Integer), schema="public")
    if op.get_bind().scalar(sa.select(sa.exists().where(
        sa.or_(routines.c.weekdays != list(range(1, 8)), routines.c.minutes != 10),
    ))):
        raise RuntimeError("Cannot downgrade with custom practice routines without losing settings.")
    op.drop_table("practice_routines", schema="public")
