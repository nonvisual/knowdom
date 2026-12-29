"""Allow 18 frozen slots and distinguish the first voluntary round on a day off."""

import sqlalchemy as sa
from alembic import op

revision = "0027_routine_missions"
down_revision = "0026_practice_routine"

_missions = sa.table("missions", sa.column("id"), sa.column("lesson_kind"), sa.column("status"), schema="public")
_exercises = sa.table("mission_exercises", sa.column("mission_id"), sa.column("ordinal"), schema="public")


def _provenance(*, voluntary: bool) -> None:
    curriculum = "'daily', 'extra', 'voluntary'" if voluntary else "'daily', 'extra'"
    op.drop_constraint("mission_lesson_provenance", "missions", schema="public", type_="check")
    op.create_check_constraint(
        "mission_lesson_provenance", "missions",
        "(lesson_kind = 'worksheet' AND source_receipt_id IS NOT NULL) OR "
        f"(lesson_kind IN ({curriculum}) AND source_receipt_id IS NULL)", schema="public",
    )


def _day_round_index(*, voluntary: bool) -> None:
    kinds = ("daily", "voluntary") if voluntary else ("daily",)
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    op.create_index(
        "one_curriculum_lesson", "missions", ["kid_id", "practice_date"], unique=True, schema="public",
        postgresql_where=_missions.c.lesson_kind.in_(kinds) & (_missions.c.status != "expired"),
    )


def _ordinal_limit(limit: int) -> None:
    op.drop_constraint("mission_exercises_ordinal_check", "mission_exercises", schema="public", type_="check")
    op.create_check_constraint("mission_exercises_ordinal_check", "mission_exercises",
                               f"ordinal BETWEEN 1 AND {limit}", schema="public")


def upgrade() -> None:
    _provenance(voluntary=True)
    _day_round_index(voluntary=True)
    _ordinal_limit(18)


def downgrade() -> None:
    voluntary = sa.select(_missions.c.id).where(_missions.c.lesson_kind == "voluntary")
    long = sa.select(_exercises.c.ordinal).where(_exercises.c.ordinal > 12)
    short = (
        sa.select(_missions.c.id)
        .join(_exercises, (_exercises.c.mission_id == _missions.c.id) & _exercises.c.ordinal.is_not(None))
        .where(_missions.c.lesson_kind == "daily", _missions.c.status != "expired")
        .group_by(_missions.c.id).having(sa.func.count() == 6)
    )
    incompatible = op.get_bind().scalar(sa.select(sa.or_(voluntary.exists(), long.exists(), short.exists())))
    if incompatible:
        raise RuntimeError("Cannot downgrade after a voluntary or resized round without losing lesson history.")
    _ordinal_limit(12)
    _day_round_index(voluntary=False)
    _provenance(voluntary=False)
