"""Freeze attempt rules and persist verdict reports."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0012_verdict_disputes"
down_revision = "0011_numeric_attempts"


def upgrade() -> None:
    op.add_column("mission_attempts", sa.Column("exercise_snapshot", JSONB()), schema="public")
    attempts = sa.table(
        "mission_attempts", sa.column("exercise_id"), sa.column("exercise_snapshot"), schema="public",
    )
    exercises = sa.table("mission_exercises", sa.column("id"), schema="public")
    op.execute(
        attempts.update().where(attempts.c.exercise_id == exercises.c.id)
        .values(exercise_snapshot=sa.func.to_jsonb(exercises.table_valued()))
    )
    op.alter_column("mission_attempts", "exercise_snapshot", nullable=False, schema="public")
    op.create_table(
        "verdict_disputes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("attempt_id", sa.Uuid(),
                  sa.ForeignKey("public.mission_attempts.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("reason", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("reason IN ('answer', 'wording', 'rule')"),
        sa.CheckConstraint("status IN ('maintainer_review', 'eligible_for_remediation')"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("verdict_disputes", schema="public")
    op.drop_column("mission_attempts", "exercise_snapshot", schema="public")
