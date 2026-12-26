"""Allow curriculum missions without worksheet provenance and retain help requests."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0020_daily_practice"
down_revision = "0019_discarded_photo_retry"


def upgrade() -> None:
    op.alter_column("missions", "source_receipt_id", nullable=True, schema="public")
    op.add_column("mission_exercises", sa.Column("help_facts", JSONB()), schema="public")
    op.create_index("one_curriculum_lesson", "missions", ["kid_id", "practice_date"],
                    unique=True, schema="public", postgresql_where=sa.column("source_receipt_id").is_(None))
    op.create_table(
        "mission_help",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_key", sa.Uuid(), primary_key=True),
        sa.Column("exercise_id", sa.Uuid(), sa.ForeignKey("public.mission_exercises.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("kind", sa.String(7), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('hint', 'example')"),
        schema="public",
    )


def downgrade() -> None:
    missions = sa.table("missions", sa.column("source_receipt_id"), schema="public")
    if op.get_bind().scalar(sa.select(missions.select().where(missions.c.source_receipt_id.is_(None)).exists())):
        raise RuntimeError("Cannot downgrade after daily practice without losing lesson history.")
    op.drop_table("mission_help", schema="public")
    op.drop_column("mission_exercises", "help_facts", schema="public")
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    op.alter_column("missions", "source_receipt_id", nullable=False, schema="public")
