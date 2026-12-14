"""Persist M1 documents, photo metadata, temporary bytes and upload replay keys."""

import sqlalchemy as sa
from alembic import op

revision = "0007_photo_upload"
down_revision = "0006_kid_auth"


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), sa.ForeignKey("public.families.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("curriculum_id", sa.String(16), nullable=False),
        sa.Column("taxonomy_version", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("contract_version", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("family_id", "id"),
        schema="public",
    )
    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("received_sha256", sa.String(64), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purge_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("contract_version", sa.Integer(), nullable=False, server_default="1"),
        sa.ForeignKeyConstraint(
            ["family_id", "document_id"], ["public.documents.family_id", "public.documents.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("family_id", "received_sha256"),
        sa.UniqueConstraint("family_id", "id"),
        sa.CheckConstraint("expires_at = uploaded_at + interval '168 hours'"),
        schema="public",
    )
    op.create_table(
        "temporary_photo_bytes",
        sa.Column(
            "photo_id", sa.Uuid(), sa.ForeignKey("public.photos.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("media_type", sa.String(16), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        schema="public",
    )
    op.create_table(
        "photo_upload_requests",
        sa.Column("family_id", sa.Uuid(), primary_key=True),
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("public.parents.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("request_key", sa.Uuid(), primary_key=True),
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.Column("duplicate", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["family_id", "photo_id"], ["public.photos.family_id", "public.photos.id"],
            ondelete="CASCADE",
        ),
        schema="public",
    )


def downgrade() -> None:
    for table in ("photo_upload_requests", "temporary_photo_bytes", "photos", "documents"):
        op.drop_table(table, schema="public")
