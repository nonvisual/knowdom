"""Persist PIN state, a single outstanding pairing code, and paired tablets."""

import sqlalchemy as sa
from alembic import op

revision = "0006_kid_auth"
down_revision = "0005_family_onboarding"


def upgrade() -> None:
    op.create_table(
        "kid_pin_auth",
        sa.Column(
            "kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("pin_hash", sa.String(97), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("code_digest", sa.String(64), unique=True),
        sa.Column("code_expires", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_table(
        "kid_tablet",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "kid_id", sa.Uuid(), sa.ForeignKey("public.kid_pin_auth.kid_id", ondelete="CASCADE"),
            nullable=False, index=True,
        ),
        sa.Column("tablet_digest", sa.String(64), nullable=False, unique=True),
        sa.Column("tablet_expires", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session_id", sa.Uuid()),
        sa.Column("session_digest", sa.String(64)),
        sa.Column("session_expires", sa.DateTime(timezone=True)),
        sa.Column("idle_expires", sa.DateTime(timezone=True)),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("kid_tablet", schema="public")
    op.drop_table("kid_pin_auth", schema="public")
