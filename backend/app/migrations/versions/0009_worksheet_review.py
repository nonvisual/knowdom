"""Persist confirmed worksheet evidence and replayable review operations."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009_worksheet_review"
down_revision = "0008_photo_extraction"


def upgrade() -> None:
    op.create_table(
        "worksheet_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("draft_revision", sa.Integer(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_practice_date", sa.Date(), nullable=False),
        sa.Column("confirmed_item", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["family_id", "document_id"], ["public.documents.family_id", "public.documents.id"],
            ondelete="CASCADE",
        ),
        schema="public",
    )
    op.create_table(
        "worksheet_review_requests",
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("public.parents.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("operation", sa.String(8), primary_key=True),
        sa.Column("request_key", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("draft_revision", sa.Integer()),
        sa.ForeignKeyConstraint(
            ["family_id", "document_id"], ["public.documents.family_id", "public.documents.id"],
            ondelete="CASCADE",
        ),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("worksheet_review_requests", schema="public")
    op.drop_table("worksheet_receipts", schema="public")
