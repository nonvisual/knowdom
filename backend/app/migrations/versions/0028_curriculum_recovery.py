"""Freeze recovery stages on curriculum exercise slots."""

import sqlalchemy as sa
from alembic import op

revision = "0028_curriculum_recovery"
down_revision = "0027_routine_missions"


def upgrade() -> None:
    op.add_column("mission_exercises", sa.Column("recovery_stage", sa.Text()), schema="public")
    op.create_check_constraint(
        "mission_exercise_recovery_stage", "mission_exercises",
        "recovery_stage IS NULL OR (recovery_stage IN ('guided', 'fresh', 'familiar')"
        " AND source_receipt_id IS NULL)",
        schema="public",
    )


def downgrade() -> None:
    exercises = sa.table("mission_exercises", sa.column("mission_id"), sa.column("recovery_stage"), schema="public")
    missions = sa.table("missions", sa.column("id"), sa.column("status"), schema="public")
    in_flight = sa.select(exercises.c.mission_id).join(missions, missions.c.id == exercises.c.mission_id).where(
        missions.c.status == "started", exercises.c.recovery_stage.is_not(None),
    )
    if op.get_bind().scalar(sa.select(in_flight.exists())):
        raise RuntimeError("Cannot downgrade while a saved recovery lesson is still in progress.")
    op.drop_constraint("mission_exercise_recovery_stage", "mission_exercises", schema="public", type_="check")
    op.drop_column("mission_exercises", "recovery_stage", schema="public")
