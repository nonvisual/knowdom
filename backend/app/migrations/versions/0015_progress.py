"""Dated, language-specific progress snapshots and pending refreshes."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0015_progress"
down_revision = "0014_active_time"


def upgrade() -> None:
    op.create_table(
        "progress",
        sa.Column("mission_id", sa.Uuid(), sa.ForeignKey("public.missions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("locale", sa.String(2), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease", sa.DateTime(timezone=True)),
        sa.Column("observations", JSONB()),
        sa.CheckConstraint("locale IN ('de', 'en')"),
        schema="public",
    )
    op.create_index("progress_expiry", "progress", ["created_at"], schema="public")


def downgrade() -> None:
    op.drop_table("progress", schema="public")
