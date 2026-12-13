"""Persist one kid profile and its consent per M1 family."""

import sqlalchemy as sa
from alembic import op

revision = "0005_family_onboarding"
down_revision = "0004_economy"


def upgrade() -> None:
    op.create_table(
        "kids",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "family_id", sa.Uuid(), sa.ForeignKey("public.families.id", ondelete="CASCADE"),
            nullable=False, unique=True,
        ),
        sa.Column("kingdom_name", sa.String(24), nullable=False),
        sa.Column("contract_version", sa.Integer, server_default="1", nullable=False),
        schema="public",
    )
    op.create_table(
        "consent_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"),
            nullable=False, unique=True,
        ),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("method", sa.String(24), nullable=False),
        sa.Column("contract_version", sa.Integer, server_default="1", nullable=False),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("consent_records", schema="public")
    op.drop_table("kids", schema="public")
