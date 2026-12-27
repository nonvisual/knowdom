"""Store the current worksheet practice focus separately from school results."""

import sqlalchemy as sa
from alembic import op

revision = "0022_practice_focus"
down_revision = "0021_optional_rounds"


def upgrade() -> None:
    op.create_table(
        "practice_focus",
        sa.Column("kid_id", sa.Uuid(), sa.ForeignKey("public.kids.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("public.documents.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("draft_revision", sa.Integer(), nullable=False),
        sa.Column("topics", sa.ARRAY(sa.Text()), nullable=False),
        sa.CheckConstraint("draft_revision >= 1", name="practice_focus_valid_revision"),
        sa.CheckConstraint(
            "topics IN (ARRAY['multiplication'], ARRAY['division'], ARRAY['multiplication', 'division'])",
            name="practice_focus_supported_topics",
        ),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("practice_focus", schema="public")
