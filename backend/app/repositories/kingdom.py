from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.economy.ledger import Cause, TreasuryScope
from app.kingdom_schema import (
    CATALOGUE,
    PURCHASE_IDS,
    Item,
    KingdomSnapshot,
    Restoration,
)
from app.repositories.economy import BERLIN

# The ledger requires a policy version on every entry. This is the policy
# in force when purchases were introduced; catalogue prices are separate.
_PURCHASE_POLICY_VERSION = 4


def _owner(scope: TreasuryScope) -> dict[str, UUID]:
    return {"family_id": scope.family_id, "kid_id": scope.kid_id}


def snapshot(connection: Connection, scope: TreasuryScope) -> KingdomSnapshot:
    row = connection.execute(text("""
        WITH entries AS (
            SELECT cause_type, cause_id, balance_after, id FROM public.economy_entry
            WHERE family_id = :family_id AND kid_id = :kid_id
        )
        SELECT kingdom_color AS color, kingdom_introduced AS introduced,
               kingdom_goal AS goal, kingdom_companion AS companion,
               COALESCE((SELECT balance_after FROM entries ORDER BY id DESC LIMIT 1), 0) AS balance,
               (SELECT count(*) FROM entries WHERE cause_type = 'mission_complete') AS lessons,
               ARRAY(SELECT cause_id FROM entries WHERE cause_type = 'purchase') AS purchased
        FROM public.kids WHERE family_id = :family_id AND id = :kid_id
    """), _owner(scope)).mappings().one()
    purchased = set(row["purchased"])
    return KingdomSnapshot(
        balance=row["balance"], lessons=row["lessons"], color=row["color"],
        introduced=row["introduced"], goal=row["goal"], companion=row["companion"],
        owned=tuple(item for item in Item if PURCHASE_IDS[item] in purchased), catalogue=CATALOGUE,
    )


def save_choices(connection: Connection, scope: TreasuryScope, state: KingdomSnapshot) -> None:
    connection.execute(text("""
        UPDATE public.kids
        SET kingdom_color = :color, kingdom_introduced = :introduced,
            kingdom_goal = :goal, kingdom_companion = :companion
        WHERE family_id = :family_id AND id = :kid_id
    """), {**_owner(scope), **state.model_dump(mode="json", include={"color", "introduced", "goal", "companion"})})


def lock_treasury(connection: Connection, scope: TreasuryScope) -> None:
    connection.execute(text("""
        INSERT INTO public.economy_treasury (family_id, kid_id)
        VALUES (:family_id, :kid_id) ON CONFLICT DO NOTHING
    """), _owner(scope))
    connection.execute(text("""
        SELECT kid_id FROM public.economy_treasury
        WHERE family_id = :family_id AND kid_id = :kid_id FOR UPDATE
    """), _owner(scope)).scalar_one()


def prior_request(connection: Connection, scope: TreasuryScope, key: UUID) -> tuple[str, UUID] | None:
    row = connection.execute(text("""
        SELECT e.cause_type, e.cause_id
        FROM public.economy_request r JOIN public.economy_entry e ON e.id = r.entry_id
        WHERE r.family_id = :family_id AND r.kid_id = :kid_id AND r.request_key = :request_key
    """), {**_owner(scope), "request_key": str(key)}).one_or_none()
    return (row.cause_type, row.cause_id) if row is not None else None


def record_purchase(
    connection: Connection, scope: TreasuryScope, restoration: Restoration, key: UUID,
    remaining: int, now: datetime,
) -> None:
    record_debit(connection, scope, PURCHASE_IDS[restoration.item], restoration.item, restoration.price,
                 key, remaining, now)


def record_debit(
    connection: Connection, scope: TreasuryScope, cause_id: UUID, basis: str, price: int, key: UUID,
    remaining: int, now: datetime,
) -> None:
    entry_id = connection.execute(text("""
        INSERT INTO public.economy_entry (
            family_id, kid_id, cause_type, cause_id, basis, idempotency_key,
            reward_policy_version, amount, committed_at, reward_day, balance_after
        ) VALUES (
            :family_id, :kid_id, :cause_type, :cause_id, :basis, :idempotency_key,
            :version, :amount, :instant, :day, :balance
        ) RETURNING id
    """), {
        **_owner(scope), "cause_type": Cause.PURCHASE.value, "cause_id": cause_id, "basis": basis,
        "idempotency_key": f"{Cause.PURCHASE}:{cause_id}", "version": _PURCHASE_POLICY_VERSION,
        "amount": -price, "instant": now, "day": now.astimezone(BERLIN).date(), "balance": remaining,
    }).scalar_one()
    connection.execute(text("""
        INSERT INTO public.economy_request (family_id, kid_id, request_key, entry_id)
        VALUES (:family_id, :kid_id, :request_key, :entry_id)
    """), {**_owner(scope), "request_key": str(key), "entry_id": entry_id})
