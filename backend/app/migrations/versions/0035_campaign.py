"""Allow campaign purchases in the existing scoped treasury."""

import sqlalchemy as sa
from alembic import op

revision = "0035_campaign"
down_revision = "0034_saved_valley"


def _purchase_labels(actions: str) -> None:
    op.drop_constraint("economy_cause_amount", "economy_entry", type_="check", schema="public")
    op.create_check_constraint(
        "economy_cause_amount", "economy_entry",
        "(cause_type = 'starter' AND cause_id = kid_id AND amount > 0)"
        " OR (cause_type = 'mission_complete' AND amount >= 0)"
        " OR (cause_type = 'compensation' AND amount <= 0)"
        " OR (cause_type = 'purchase' AND amount < 0 AND (basis IN ("
        "'flowers', 'banner', 'bridge', 'garden', 'nest', 'pond', 'treehouse', "
        "'mill', 'sanctuary', 'tower', 'market', 'castle', 'ranger_lodge', 'lab', 'workshop')"
        f" OR basis ~ '^(upgrade|buy_finish|research|search|outing|buy_bed|buy_toy{actions}):[a-z_]+(:[a-z_]+)?$'))",
        schema="public",
    )


def upgrade() -> None:
    _purchase_labels("|campaign")


def downgrade() -> None:
    kids = sa.table("kids", sa.column("valley", sa.JSON), schema="public")
    if op.get_bind().scalar(sa.select(sa.select(kids.c.valley).where(
        kids.c.valley["campaign_cycle"].is_not(None),
    ).exists())):
        raise RuntimeError("Cannot downgrade after saved valley commands using campaign state")
    _purchase_labels("")
