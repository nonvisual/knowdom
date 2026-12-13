"""Persist family identities and revocable parent sessions."""

import sqlalchemy as sa
from alembic import op

revision = "0003_parent_auth"
down_revision = "0002_queue"


def upgrade() -> None:
    op.create_table("families", sa.Column("id", sa.Uuid(), primary_key=True), schema="public")
    op.create_table(
        "parents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "family_id", sa.Uuid(), sa.ForeignKey("public.families.id", ondelete="CASCADE"),
            nullable=False, index=True,
        ),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(128), nullable=False),
        schema="public",
    )
    op.create_table(
        "parent_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "parent_id", sa.Uuid(), sa.ForeignKey("public.parents.id", ondelete="CASCADE"),
            nullable=False, index=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_table(
        "parent_refresh_tokens",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column(
            "session_id", sa.Uuid(), sa.ForeignKey("public.parent_sessions.id", ondelete="CASCADE"),
            nullable=False, index=True,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        schema="public",
    )


def downgrade() -> None:
    for table in ("parent_refresh_tokens", "parent_sessions", "parents", "families"):
        op.drop_table(table, schema="public")
