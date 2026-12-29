"""Persist kingdom choices and allow negative purchase entries."""

import sqlalchemy as sa
from alembic import op

revision = "0031_kingdom"
down_revision = "0030_ember_rewards"

_REWARD_CAUSES = (
    "(cause_type = 'starter' AND cause_id = kid_id AND amount > 0)"
    " OR (cause_type = 'mission_complete' AND amount >= 0)"
    " OR (cause_type = 'compensation' AND amount <= 0)"
)
_COLORS = "'gold', 'berry', 'ocean', 'forest', 'violet', 'sunset'"
_ITEMS = (
    "'flowers', 'banner', 'bridge', 'garden', 'nest', 'pond', 'treehouse', "
    "'mill', 'sanctuary', 'tower', 'market', 'castle'"
)


def _replace_cause_constraint(condition: str) -> None:
    op.drop_constraint("economy_cause_amount", "economy_entry", type_="check", schema="public")
    op.create_check_constraint("economy_cause_amount", "economy_entry", condition, schema="public")


def upgrade() -> None:
    op.add_column(
        "kids", sa.Column("kingdom_color", sa.Text, nullable=False, server_default="gold"), schema="public",
    )
    op.add_column(
        "kids", sa.Column("kingdom_introduced", sa.Boolean, nullable=False, server_default=sa.false()),
        schema="public",
    )
    op.add_column("kids", sa.Column("kingdom_goal", sa.Text), schema="public")
    op.add_column(
        "kids", sa.Column("kingdom_companion", sa.Text, nullable=False, server_default="dragon"),
        schema="public",
    )
    op.create_check_constraint("kingdom_color", "kids", f"kingdom_color IN ({_COLORS})", schema="public")
    op.create_check_constraint("kingdom_goal", "kids", f"kingdom_goal IN ({_ITEMS})", schema="public")
    op.create_check_constraint(
        "kingdom_companion", "kids", "kingdom_companion IN ('dragon', 'fox', 'owl', 'turtle')", schema="public",
    )
    _replace_cause_constraint(
        f"{_REWARD_CAUSES} OR (cause_type = 'purchase' AND amount < 0 AND basis IN ({_ITEMS}))",
    )


def downgrade() -> None:
    # Validation intentionally refuses downgrade with committed purchases, instead
    # of erasing ownership or changing the balance chain. The migration is atomic.
    _replace_cause_constraint(_REWARD_CAUSES)
    for column in ("kingdom_color", "kingdom_introduced", "kingdom_goal", "kingdom_companion"):
        op.drop_column("kids", column, schema="public")
