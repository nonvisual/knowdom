"""Install the Ember mission policy without rewriting committed grants."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert

revision = "0030_ember_rewards"
down_revision = "0029_mission_slots"

_policy = sa.table("economy_policy", *(sa.column(name) for name in (
    "version", "starter_coins", "first_mission_coins", "later_mission_coins", "perfect_bonus_percent",
    "one_mistake_bonus_percent", "daily_mission_cap",
)), schema="public")
_ledger = sa.table("economy_entry", sa.column("reward_policy_version"), schema="public")


def upgrade() -> None:
    op.execute(insert(_policy).from_select(_policy.columns.keys(), sa.select(
        sa.literal(4), *list(_policy.columns)[1:],
    ).where(_policy.c.version == 1)).on_conflict_do_nothing(index_elements=["version"]))


def downgrade() -> None:
    # A policy is required by its committed grants even when an older writer is active.
    in_use = sa.select(_ledger.c.reward_policy_version).where(_ledger.c.reward_policy_version == 4).exists()
    op.execute(_policy.delete().where(_policy.c.version == 4, ~in_use))
