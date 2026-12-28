"""Keep a main mission and a side mission saved independently."""

import sqlalchemy as sa
from alembic import op

revision = "0029_mission_slots"
down_revision = "0028_curriculum_recovery"
_missions = sa.table("missions", *(sa.column(name) for name in
                     ("kid_id", "practice_date", "status", "lesson_kind", "independent")), schema="public")
_starts = sa.table("mission_start_requests", sa.column("binding"), schema="public")
_ledger = sa.table("economy_entry", sa.column("reward_policy_version"), schema="public")
_policy = sa.table("economy_policy", *(sa.column(name) for name in (
    "version", "starter_coins", "first_mission_coins", "later_mission_coins", "perfect_bonus_percent",
    "one_mistake_bonus_percent", "daily_mission_cap",
)), schema="public")
_main = _missions.c.lesson_kind == "daily"
_started = _missions.c.status == "started"
_legacy_day_round = _missions.c.lesson_kind.in_(("daily", "voluntary")) & (_missions.c.status != "expired")
# Keep the prior index name on the worksheet/optional slot.
_active_indexes = (("mission_active_main", _main), ("mission_one_active", ~_main))


def _provenance(*, sides: bool) -> None:
    kinds = "'daily', 'voluntary', 'extra'" + (", 'side'" if sides else "")
    op.drop_constraint("mission_lesson_provenance", "missions", schema="public", type_="check")
    op.create_check_constraint(
        "mission_lesson_provenance", "missions",
        "(lesson_kind = 'worksheet' AND source_receipt_id IS NOT NULL) OR "
        f"(lesson_kind IN ({kinds}) AND source_receipt_id IS NULL)", schema="public",
    )


def upgrade() -> None:
    op.add_column("missions", sa.Column("independent", sa.Boolean(), nullable=False, server_default=sa.false()),
                  schema="public")
    for column in (sa.Column("side_mode", sa.Text()), sa.Column("side_minutes", sa.Integer()),
                   sa.Column("side_skill", sa.Text())):
        op.add_column("missions", column, schema="public")
    op.add_column("mission_start_requests", sa.Column("binding", sa.Text()), schema="public")
    _provenance(sides=True)
    op.create_check_constraint(
        "mission_side_selection", "missions",
        "(lesson_kind <> 'side' AND side_mode IS NULL AND side_minutes IS NULL AND side_skill IS NULL) OR "
        "(lesson_kind = 'side' AND independent AND side_mode IS NOT NULL AND side_minutes IS NOT NULL "
        "AND side_minutes IN (5, 10) AND ((side_mode IN ('mixed', 'retry') AND side_skill IS NULL) OR "
        "(side_mode = 'topic' AND side_skill IS NOT NULL AND side_skill IN "
        "('multiplication', 'division', 'comparison', 'tens', 'hundreds', 'thousands', 'addition', 'subtraction'))))",
        schema="public",
    )
    op.drop_index("mission_one_active", table_name="missions", schema="public")
    for index, slot in _active_indexes:
        op.create_index(index, "missions", ["kid_id"], unique=True, schema="public",
                        postgresql_where=_started & slot)
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    op.create_index("one_curriculum_lesson", "missions", ["kid_id", "practice_date"], unique=True, schema="public",
                    postgresql_where=_missions.c.independent.is_(False) & _legacy_day_round)
    op.create_index("one_main_per_day", "missions", ["kid_id", "practice_date"], unique=True, schema="public",
                    postgresql_where=_main & (_missions.c.independent.is_(True) | (_missions.c.status != "expired")))
    op.execute(_policy.insert().from_select(_policy.columns.keys(), sa.select(
        sa.literal(3), *list(_policy.columns)[1:],
    ).where(_policy.c.version == 1)))


def downgrade() -> None:
    needing_binding = sa.select(_starts.c.binding).where(_starts.c.binding.is_not(None)).exists()
    needing_policy = sa.select(_ledger.c.reward_policy_version).where(_ledger.c.reward_policy_version == 3).exists()
    saved = sa.select(_missions.c.kid_id).where(_missions.c.independent.is_(True)).exists()
    incompatible = op.get_bind().scalar(sa.select(sa.or_(saved, needing_binding, needing_policy)))
    if incompatible:
        raise RuntimeError("Cannot downgrade independent missions without losing mission history or start replay.")
    op.execute(_policy.delete().where(_policy.c.version == 3))
    op.drop_index("one_main_per_day", table_name="missions", schema="public")
    op.drop_index("one_curriculum_lesson", table_name="missions", schema="public")
    op.create_index("one_curriculum_lesson", "missions", ["kid_id", "practice_date"], unique=True, schema="public",
                    postgresql_where=_legacy_day_round)
    for index, _ in _active_indexes:
        op.drop_index(index, table_name="missions", schema="public")
    op.create_index("mission_one_active", "missions", ["kid_id"], unique=True, schema="public",
                    postgresql_where=_started)
    op.drop_constraint("mission_side_selection", "missions", schema="public", type_="check")
    _provenance(sides=False)
    op.drop_column("mission_start_requests", "binding", schema="public")
    for column in ("side_skill", "side_minutes", "side_mode", "independent"):
        op.drop_column("missions", column, schema="public")
