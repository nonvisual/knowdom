"""Install a five-Ember starter policy without rewriting ledger entries."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert

revision = "0033_starter_budget"
down_revision = "0032_kingdom"

_policy = sa.table("economy_policy", *(sa.column(name) for name in (
    "version", "starter_coins", "first_mission_coins", "later_mission_coins", "perfect_bonus_percent",
    "one_mistake_bonus_percent", "daily_mission_cap",
)), schema="public")
_ledger = sa.table("economy_entry", sa.column("reward_policy_version"), schema="public")


def upgrade() -> None:
    op.execute(insert(_policy).values(
        version=5, starter_coins=5, first_mission_coins=10, later_mission_coins=5,
        perfect_bonus_percent=50, one_mistake_bonus_percent=10, daily_mission_cap=40,
    ).on_conflict_do_nothing(index_elements=["version"]))


def downgrade() -> None:
    # Keep the immutable policy wherever an existing grant still references it.
    in_use = sa.select(_ledger.c.reward_policy_version).where(_ledger.c.reward_policy_version == 5).exists()
    op.execute(_policy.delete().where(_policy.c.version == 5, ~in_use))
