"""Persist one default mission per child and practice date."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0010_first_mission"
down_revision = "0009_worksheet_review"


def upgrade() -> None:
    op.create_table(
        "missions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("source_receipt_id", sa.Uuid(),
                  sa.ForeignKey("public.worksheet_receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("practice_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("topic_id", sa.String(16), nullable=False),
        sa.UniqueConstraint("kid_id", "practice_date"),
        sa.CheckConstraint("status IN ('started', 'completed', 'expired')"),
        schema="public",
    )
    op.create_table(
        "mission_exercises",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("mission_id", sa.Uuid(), sa.ForeignKey("public.missions.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("parameters", JSONB(), nullable=False),
        sa.Column("key_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("answer_key", sa.String(16), nullable=False),
        sa.Column("acceptance", JSONB(), nullable=False),
        sa.Column("rule_version", sa.String(32), nullable=False),
        sa.Column("template_version", sa.String(32), nullable=False),
        sa.Column("verifier_version", sa.String(32), nullable=False),
        sa.UniqueConstraint("mission_id", "ordinal"),
        sa.CheckConstraint("ordinal BETWEEN 1 AND 12"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("mission_exercises", schema="public")
    op.drop_table("missions", schema="public")
