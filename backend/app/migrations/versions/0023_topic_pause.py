"""Persist topic pauses, replay keys and the identity of each easy return."""

import sqlalchemy as sa
from alembic import op

revision = "0023_topic_pause"
down_revision = "0022_practice_focus"

_missions = sa.table("missions", sa.column("lesson_kind"), sa.column("status"), schema="public")


def _daily_index(predicate: sa.ColumnElement[bool]) -> None:
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    op.create_index("one_curriculum_lesson", "missions", ["kid_id", "practice_date"],
                    unique=True, schema="public", postgresql_where=predicate)


def upgrade() -> None:
    # A null ordinal retires an unattempted prompt without destroying its
    # frozen rule, help history or defer replay. Its slot can be reused.
    op.alter_column("mission_exercises", "ordinal", nullable=True, schema="public")
    op.add_column(
        "mission_exercises", sa.Column("return_for_pause", sa.Uuid()), schema="public",
    )
    op.create_table(
        "topic_pauses",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("topic", sa.String(14), primary_key=True),
        sa.Column("exercise_id", sa.Uuid(), sa.ForeignKey("public.mission_exercises.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("returns_on", sa.Date(), nullable=False),
        sa.CheckConstraint("topic IN ('multiplication', 'division')", name="topic_pause_supported_topic"),
        schema="public",
    )
    op.create_table(
        "mission_defers",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_key", sa.Uuid(), primary_key=True),
        sa.Column("exercise_id", sa.Uuid(), sa.ForeignKey("public.mission_exercises.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        schema="public",
    )
    # A stopped round must not block a fresh daily round after a new
    # schoolwork confirmation on the same day.
    _daily_index((_missions.c.lesson_kind == "daily") & (_missions.c.status != "expired"))


def downgrade() -> None:
    defers = sa.table("mission_defers", sa.column("exercise_id"), schema="public")
    if op.get_bind().scalar(sa.select(defers.select().exists())):
        raise RuntimeError("Cannot downgrade after a topic pause without losing lesson history.")
    _daily_index(_missions.c.lesson_kind == "daily")
    op.drop_table("mission_defers", schema="public")
    op.drop_table("topic_pauses", schema="public")
    op.drop_column("mission_exercises", "return_for_pause", schema="public")
    op.alter_column("mission_exercises", "ordinal", nullable=False, schema="public")
