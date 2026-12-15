"""Store advice separately so older summary readers still see a facts array."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0017_practice_advice"
down_revision = "0016_repeat_practice"


def upgrade() -> None:
    op.add_column("progress", sa.Column("advice", JSONB()), schema="public")


def downgrade() -> None:
    op.drop_column("progress", "advice", schema="public")
