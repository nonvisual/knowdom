"""Store one expiring synthetic candidate batch per learner and mission type."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0018_teacher_pool"
down_revision = "0017_practice_advice"


def upgrade() -> None:
    op.create_table(
        "teacher_pool",
        sa.Column("kid_id", UUID(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("mission_type", sa.String(13), primary_key=True),
        sa.Column("context", sa.String(64), nullable=False),
        sa.Column("lease", UUID(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trace", sa.String(32), nullable=True),
        sa.Column("batch", JSONB(), nullable=True),
        sa.CheckConstraint("mission_type IN ('fresh', 'reinforcement')", name="teacher_pool_mission_type"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("teacher_pool", schema="public")
