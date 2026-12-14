"""Persist mission attempt phases, completion and daily review inputs."""

import sqlalchemy as sa
from alembic import op

revision = "0011_numeric_attempts"
down_revision = "0010_first_mission"


def upgrade() -> None:
    op.add_column(
        "missions", sa.Column("completed_at", sa.DateTime(timezone=True)), schema="public",
    )
    op.create_table(
        "mission_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("exercise_id", sa.Uuid(), sa.ForeignKey("public.mission_exercises.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("phase", sa.Integer(), nullable=False),
        sa.Column("answer", sa.String(64), nullable=False),
        sa.Column("verdict", sa.String(9), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("exercise_id", "phase"),
        sa.CheckConstraint("phase IN (1, 2)"),
        sa.CheckConstraint("verdict IN ('correct', 'incorrect')"),
        schema="public",
    )
    op.create_table(
        "mission_attempt_requests",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("request_key", sa.Uuid(), primary_key=True),
        sa.Column("attempt_id", sa.Uuid(), sa.ForeignKey("public.mission_attempts.id", ondelete="CASCADE"),
                  nullable=False),
        schema="public",
    )
    op.create_table(
        "mission_topic_reviews",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("curriculum_id", sa.String(16), primary_key=True),
        sa.Column("taxonomy_version", sa.String(24), primary_key=True),
        sa.Column("topic_id", sa.String(16), primary_key=True),
        sa.Column("review_date", sa.Date(), primary_key=True),
        sa.Column("attempt_id", sa.Uuid(), sa.ForeignKey("public.mission_attempts.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("rating", sa.String(5), nullable=False),
        sa.CheckConstraint("rating IN ('again', 'hard', 'good')"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("mission_topic_reviews", schema="public")
    op.drop_table("mission_attempt_requests", schema="public")
    op.drop_table("mission_attempts", schema="public")
    op.drop_column("missions", "completed_at", schema="public")
