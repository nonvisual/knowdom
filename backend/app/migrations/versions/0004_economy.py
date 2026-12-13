"""Persist the M1 reward policy and append-only treasury."""

import sqlalchemy as sa
from alembic import op

revision = "0004_economy"
down_revision = "0003_parent_auth"


def upgrade() -> None:
    policy = op.create_table(
        "economy_policy",
        sa.Column("version", sa.Integer, primary_key=True),
        sa.Column("starter_coins", sa.Integer, nullable=False),
        sa.Column("first_mission_coins", sa.Integer, nullable=False),
        sa.Column("later_mission_coins", sa.Integer, nullable=False),
        sa.Column("perfect_bonus_percent", sa.Integer, nullable=False),
        sa.Column("one_mistake_bonus_percent", sa.Integer, nullable=False),
        sa.Column("daily_mission_cap", sa.Integer, nullable=False),
        schema="public",
    )
    op.bulk_insert(policy, [{
        "version": 1,
        "starter_coins": 100,
        "first_mission_coins": 10,
        "later_mission_coins": 5,
        "perfect_bonus_percent": 50,
        "one_mistake_bonus_percent": 10,
        "daily_mission_cap": 40,
    }])
    op.create_table(
        "economy_treasury",
        sa.Column("family_id", sa.Uuid, primary_key=True),
        sa.Column("kid_id", sa.Uuid, primary_key=True),
        schema="public",
    )
    op.create_table(
        "economy_entry",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("family_id", sa.Uuid, nullable=False),
        sa.Column("kid_id", sa.Uuid, nullable=False),
        sa.Column("cause_type", sa.String, nullable=False),
        sa.Column("cause_id", sa.Uuid, nullable=False),
        sa.Column("basis", sa.Text, nullable=False),
        sa.Column("idempotency_key", sa.String, nullable=False),
        sa.Column(
            "reward_policy_version", sa.Integer, sa.ForeignKey("public.economy_policy.version"),
            nullable=False,
        ),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reward_day", sa.Date, nullable=False),
        sa.Column("balance_after", sa.BigInteger, nullable=False),
        sa.Column("contract_version", sa.Integer, server_default="1", nullable=False),
        sa.ForeignKeyConstraint(
            ["family_id", "kid_id"],
            ["public.economy_treasury.family_id", "public.economy_treasury.kid_id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("family_id", "kid_id", "cause_type", "cause_id"),
        sa.UniqueConstraint("family_id", "kid_id", "id"),
        sa.CheckConstraint("balance_after >= 0", name="economy_balance_floor"),
        sa.CheckConstraint(
            "(cause_type = 'starter' AND cause_id = kid_id AND amount > 0)"
            " OR (cause_type = 'mission_complete' AND amount >= 0)"
            " OR (cause_type = 'compensation' AND amount <= 0)",
            name="economy_cause_amount",
        ),
        schema="public",
    )
    op.create_index(
        "economy_entry_daily",
        "economy_entry",
        ["family_id", "kid_id", "cause_type", "reward_day"],
        schema="public",
    )
    op.create_table(
        "economy_request",
        sa.Column("family_id", sa.Uuid, primary_key=True),
        sa.Column("kid_id", sa.Uuid, primary_key=True),
        sa.Column("request_key", sa.String(255), primary_key=True),
        sa.Column("entry_id", sa.BigInteger, nullable=False),
        sa.ForeignKeyConstraint(
            ["family_id", "kid_id", "entry_id"],
            ["public.economy_entry.family_id", "public.economy_entry.kid_id", "public.economy_entry.id"],
            ondelete="CASCADE",
        ),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("economy_request", schema="public")
    op.drop_table("economy_entry", schema="public")
    op.drop_table("economy_treasury", schema="public")
    op.drop_table("economy_policy", schema="public")
