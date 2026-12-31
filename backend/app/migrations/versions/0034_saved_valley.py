"""Preserve old companions and persist the lesson-driven valley."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0034_saved_valley"
down_revision = "0033_starter_budget"

_REWARD_CAUSES = (
    "(cause_type = 'starter' AND cause_id = kid_id AND amount > 0)"
    " OR (cause_type = 'mission_complete' AND amount >= 0)"
    " OR (cause_type = 'compensation' AND amount <= 0)"
)
_LEGACY_SITES = (
    "'flowers', 'banner', 'bridge', 'garden', 'nest', 'pond', 'treehouse', "
    "'mill', 'sanctuary', 'tower', 'market', 'castle'"
)
_kids = sa.table("kids", *(sa.column(name) for name in (
    "id", "family_id", "kingdom_companion", "valley",
)), schema="public")
_entries = sa.table("economy_entry", *(sa.column(name) for name in (
    "kid_id", "family_id", "cause_type", "cause_id",
)), schema="public")
_requests = sa.table("valley_request", sa.column("request_key"), schema="public")


def _replace_cause_constraint(purchase_basis: str) -> None:
    op.drop_constraint("economy_cause_amount", "economy_entry", type_="check", schema="public")
    op.create_check_constraint(
        "economy_cause_amount", "economy_entry",
        f"{_REWARD_CAUSES} OR (cause_type = 'purchase' AND amount < 0 AND ({purchase_basis}))",
        schema="public",
    )


def upgrade() -> None:
    op.add_column("kids", sa.Column("valley", postgresql.JSONB), schema="public")
    op.create_table(
        "valley_request",
        sa.Column("family_id", sa.Uuid, primary_key=True),
        sa.Column("kid_id", sa.Uuid, primary_key=True),
        sa.Column("request_key", sa.Uuid, primary_key=True),
        sa.Column("command", postgresql.JSONB, nullable=False),
        sa.ForeignKeyConstraint(
            ["family_id", "kid_id"], ["public.economy_treasury.family_id", "public.economy_treasury.kid_id"],
            ondelete="CASCADE",
        ),
        schema="public",
    )
    _replace_cause_constraint(
        f"basis IN ({_LEGACY_SITES}, 'ranger_lodge', 'lab', 'workshop')"
        " OR basis ~ '^(upgrade|buy_finish|research|search|outing|buy_bed|buy_toy):[a-z_]+(:[a-z_]+)?$'",
    )
    # Under the old rules all purchased habitats conferred companions,
    # including those the child never selected as their active companion.
    homes = sa.values(sa.column("pet", sa.Text), sa.column("purchase", sa.Text), name="homes").data([
        ("dragon", None),
        ("fox", "a049062f-1667-518c-bbca-8bee33c88068"),
        ("turtle", "3f44eeb2-6300-5b19-8213-8e42ad87f119"),
        ("owl", "3b9c5cc7-bd52-5a87-b2bc-446efb223c34"),
    ])
    owner = (_entries.c.kid_id == _kids.c.id, _entries.c.family_id == _kids.c.family_id)
    lessons = sa.select(sa.func.count()).where(
        *owner, _entries.c.cause_type == "mission_complete",
    ).correlate(_kids).scalar_subquery()
    purchased = sa.select(_entries.c.cause_id).where(
        *owner, _entries.c.cause_type == "purchase", _entries.c.cause_id == sa.cast(homes.c.purchase, sa.Uuid),
    ).correlate(_kids, homes).exists()
    pets = sa.select(sa.func.jsonb_object_agg(
        homes.c.pet, sa.func.jsonb_build_object("growth", sa.func.least(25, lessons)),
    )).where(
        sa.or_(homes.c.purchase.is_(None), homes.c.pet == _kids.c.kingdom_companion, purchased),
    ).correlate(_kids).scalar_subquery()
    op.execute(_kids.update().values(
        valley=sa.func.jsonb_build_object("encounters", sa.cast(sa.literal("[]"), postgresql.JSONB), "beds", pets),
    ))


def downgrade() -> None:
    # Do not silently drop free crops, names or other saved choices. Upgraded
    # but unplayed saves can roll back: the seed above only mirrors legacy data.
    if op.get_bind().scalar(sa.select(sa.select(_requests.c.request_key).exists())):
        raise RuntimeError("Cannot downgrade after saved valley commands")
    _replace_cause_constraint(f"basis IN ({_LEGACY_SITES})")
    op.drop_table("valley_request", schema="public")
    op.drop_column("kids", "valley", schema="public")
