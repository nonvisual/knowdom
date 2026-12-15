"""Remember pooled pages and the parent's exclusions."""

import sqlalchemy as sa
from alembic import op

revision = "0013_mixed_practice"
down_revision = "0012_verdict_disputes"


def upgrade() -> None:
    op.add_column("worksheet_receipts", sa.Column(
        "excluded", sa.ARRAY(sa.Integer()), nullable=False, server_default="{}",
    ), schema="public")
    links = op.create_table(
        "mission_pages",
        sa.Column("mission_id", sa.Uuid(), sa.ForeignKey("public.missions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("public.worksheet_receipts.id", ondelete="CASCADE"),
                  primary_key=True),
        schema="public",
    )
    missions = sa.table("missions", sa.column("id"), sa.column("source_receipt_id"), schema="public")
    op.execute(links.insert().from_select(
        ["mission_id", "receipt_id"], sa.select(missions.c.id, missions.c.source_receipt_id),
    ))


def downgrade() -> None:
    op.drop_table("mission_pages", schema="public")
    op.drop_column("worksheet_receipts", "excluded", schema="public")
