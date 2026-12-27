"""Distinguish daily lessons, optional rounds and worksheet practice."""

import sqlalchemy as sa
from alembic import op

revision = "0021_optional_rounds"
down_revision = "0020_daily_practice"

_missions = sa.table("missions", sa.column("lesson_kind"), sa.column("source_receipt_id"), schema="public")


def _unique_daily(predicate: sa.ColumnElement[bool]) -> None:
    op.create_index("one_curriculum_lesson", "missions", ["kid_id", "practice_date"],
                    unique=True, schema="public", postgresql_where=predicate)


def upgrade() -> None:
    op.add_column(
        "missions", sa.Column("lesson_kind", sa.String(9), nullable=False, server_default="worksheet"),
        schema="public",
    )
    op.execute(_missions.update().where(_missions.c.source_receipt_id.is_(None)).values(lesson_kind="daily"))
    op.create_check_constraint(
        "mission_lesson_provenance", "missions",
        "(lesson_kind = 'worksheet' AND source_receipt_id IS NOT NULL) OR "
        "(lesson_kind IN ('daily', 'extra') AND source_receipt_id IS NULL)", schema="public",
    )
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    _unique_daily(_missions.c.lesson_kind == "daily")


def downgrade() -> None:
    extras = sa.select(_missions.c.lesson_kind).where(_missions.c.lesson_kind == "extra")
    if op.get_bind().scalar(sa.select(extras.exists())):
        raise RuntimeError("Cannot downgrade optional rounds without losing lesson history.")
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    _unique_daily(_missions.c.source_receipt_id.is_(None))
    op.drop_constraint("mission_lesson_provenance", "missions", schema="public")
    op.drop_column("missions", "lesson_kind", schema="public")
