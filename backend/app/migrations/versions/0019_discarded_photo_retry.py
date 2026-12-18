"""Allow fresh uploads after discard without replacing photo history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import IntegrityError

revision = "0019_discarded_photo_retry"
down_revision = "0018_teacher_pool"

DIGEST_COLUMNS = ["family_id", "received_sha256"]
HISTORICAL_UNIQUE = "photos_family_id_received_sha256_key"
RESERVED_DIGESTS = "photos_reserved_family_digest"


def upgrade() -> None:
    op.create_index(
        RESERVED_DIGESTS, "photos", DIGEST_COLUMNS, unique=True, schema="public",
        postgresql_where=sa.column("status") != "discarded",
    )
    op.drop_constraint(HISTORICAL_UNIQUE, "photos", type_="unique", schema="public")


def downgrade() -> None:
    try:
        op.create_unique_constraint(HISTORICAL_UNIQUE, "photos", DIGEST_COLUMNS, schema="public")
    except IntegrityError:
        raise RuntimeError("Cannot restore permanent photo uniqueness: retry history exists") from None
    op.drop_index(RESERVED_DIGESTS, table_name="photos", schema="public")
