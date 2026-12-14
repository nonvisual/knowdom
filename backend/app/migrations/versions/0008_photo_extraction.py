"""Persist bounded extraction work and local notices; shorten temporary retention."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_photo_extraction"
down_revision = "0007_photo_upload"

photos = sa.table(
    "photos", sa.column("uploaded_at"), sa.column("expires_at"), sa.column("purge_at"),
    schema="public",
)


def upgrade() -> None:
    op.drop_constraint("photos_check", "photos", schema="public")
    deadline = photos.c.uploaded_at + sa.func.make_interval(0, 0, 0, 0, 1)
    op.execute(photos.update().values(
        expires_at=deadline,
        purge_at=sa.case((photos.c.purge_at.is_not(None), sa.func.least(photos.c.purge_at, deadline))),
    ))
    op.create_check_constraint(
        "photo_expiry_from_upload", "photos", "expires_at = uploaded_at + interval '1 hour'",
        schema="public",
    )
    op.add_column(
        "photos", sa.Column("extraction_attempt", sa.Integer(), nullable=False, server_default="0"),
        schema="public",
    )
    op.add_column(
        "photos", sa.Column("purged_at", sa.DateTime(timezone=True)), schema="public",
    )
    op.create_index(
        "photos_due_for_purge", "photos",
        [sa.func.least(sa.column("expires_at"), sa.column("purge_at"))],
        schema="public", postgresql_where=sa.column("purged_at").is_(None),
    )
    op.create_table(
        "temporary_photo_drafts",
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("public.documents.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        schema="public",
    )
    op.create_table(
        "local_photo_notices",
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("public.documents.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("code", sa.String(24), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("local_photo_notices", schema="public")
    op.drop_table("temporary_photo_drafts", schema="public")
    op.drop_index("photos_due_for_purge", table_name="photos", schema="public")
    op.drop_column("photos", "purged_at", schema="public")
    op.drop_column("photos", "extraction_attempt", schema="public")
    op.drop_constraint("photo_expiry_from_upload", "photos", schema="public")
    op.execute(photos.update().values(
        expires_at=photos.c.uploaded_at + sa.func.make_interval(0, 0, 0, 0, 168),
    ))
    op.create_check_constraint(
        "photos_check", "photos", "expires_at = uploaded_at + interval '168 hours'", schema="public",
    )
