"""Persist repeat missions, start replay and frozen page provenance."""

import sqlalchemy as sa
from alembic import op

from app.repositories.legacy_reviews import reconcile_0016_legacy_reviews

revision = "0016_repeat_practice"
down_revision = "0015_progress"

missions = sa.table("missions", *(sa.column(name) for name in
                   ("id", "practice_date", "started_at", "sequence", "status", "review_date_anchored")), schema="public")
pages = sa.table("mission_pages", sa.column("receipt_id"), sa.column("mission_id"), sa.column("is_new"),
                 schema="public")
exercises = sa.table("mission_exercises", sa.column("mission_id"), schema="public")
policy = sa.table("economy_policy", *(sa.column(name) for name in (
    "version", "starter_coins", "first_mission_coins", "later_mission_coins", "perfect_bonus_percent",
    "one_mistake_bonus_percent", "daily_mission_cap",
)), schema="public")


def upgrade() -> None:
    op.add_column("missions", sa.Column("sequence", sa.Integer(), nullable=False, server_default="1"),
                  schema="public")
    op.add_column("missions", sa.Column("review_date_anchored", sa.Boolean(), nullable=False,
                                        server_default=sa.false()), schema="public", if_not_exists=True)
    op.execute(missions.update().where(missions.c.status == "started").values(review_date_anchored=True))
    reconcile_0016_legacy_reviews(op.get_bind())
    op.drop_constraint("missions_kid_id_practice_date_key", "missions", schema="public")
    op.create_unique_constraint("mission_day_sequence", "missions", ["kid_id", "practice_date", "sequence"],
                                schema="public")
    op.create_check_constraint("mission_positive_sequence", "missions", "sequence >= 1", schema="public")
    op.create_index("mission_one_active", "missions", ["kid_id"], unique=True, schema="public",
                    postgresql_where=sa.column("status") == "started")
    op.create_unique_constraint("mission_kid_identity", "missions", ["kid_id", "id"], schema="public")
    op.create_table(
        "mission_start_requests",
        sa.Column("kid_id", sa.Uuid(), primary_key=True),
        sa.Column("request_key", sa.Uuid(), primary_key=True),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["kid_id", "mission_id"], ["public.missions.kid_id", "public.missions.id"],
                                ondelete="CASCADE"),
        schema="public",
    )
    op.add_column("mission_pages", sa.Column("is_new", sa.Boolean()), schema="public")
    sole_pool = sa.select(pages.c.mission_id).group_by(pages.c.mission_id).having(sa.func.count() == 1)
    has_exercises = sa.select(exercises.c.mission_id).where(exercises.c.mission_id == missions.c.id).exists()
    uses = sa.select(pages.c.mission_id, pages.c.receipt_id, sa.func.row_number().over(
        partition_by=pages.c.receipt_id, order_by=(missions.c.practice_date, missions.c.started_at, missions.c.id),
    ).label("use_number")).join(missions, missions.c.id == pages.c.mission_id).where(
        pages.c.mission_id.in_(sole_pool), has_exercises,
    ).subquery()
    op.execute(pages.update().where(
        pages.c.mission_id == uses.c.mission_id, pages.c.receipt_id == uses.c.receipt_id,
    ).values(is_new=uses.c.use_number == 1))
    op.add_column("mission_exercises", sa.Column("source_receipt_id", sa.Uuid()), schema="public")
    op.create_foreign_key("exercise_page", "mission_exercises", "mission_pages",
                          ["mission_id", "source_receipt_id"], ["mission_id", "receipt_id"],
                          source_schema="public", referent_schema="public")
    op.create_index("mission_pages_receipt", "mission_pages", ["receipt_id"], schema="public")
    op.execute(policy.insert().from_select(policy.columns.keys(), sa.select(
        sa.literal(2), *list(policy.columns)[1:],
    ).where(policy.c.version == 1)))


def downgrade() -> None:
    starts = sa.table("mission_start_requests", sa.column("mission_id"), schema="public")
    ledger = sa.table("economy_entry", sa.column("reward_policy_version"), schema="public")
    in_use = op.get_bind().scalar(sa.select(sa.or_(
        sa.select(starts.c.mission_id).exists(),
        sa.select(missions.c.id).where(missions.c.sequence > 1).exists(),
        sa.select(ledger.c.reward_policy_version).where(ledger.c.reward_policy_version == 2).exists(),
    )))
    if in_use:
        raise RuntimeError("Cannot downgrade repeat practice after use without losing mission history.")
    op.execute(policy.delete().where(policy.c.version == 2))
    op.drop_index("mission_pages_receipt", table_name="mission_pages", schema="public")
    op.drop_constraint("exercise_page", "mission_exercises", schema="public")
    op.drop_column("mission_exercises", "source_receipt_id", schema="public")
    op.drop_column("mission_pages", "is_new", schema="public")
    op.drop_table("mission_start_requests", schema="public")
    op.drop_constraint("mission_kid_identity", "missions", schema="public")
    op.drop_index("mission_one_active", table_name="missions", schema="public")
    op.drop_constraint("mission_positive_sequence", "missions", schema="public")
    op.drop_constraint("mission_day_sequence", "missions", schema="public")
    op.drop_column("missions", "sequence", schema="public")
    op.create_unique_constraint("missions_kid_id_practice_date_key", "missions", ["kid_id", "practice_date"],
                                schema="public")
