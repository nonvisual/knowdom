from datetime import UTC
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, RowMapping, text

from app.core.economy.ledger import (
    Cause,
    Compensation,
    IdempotencyConflict,
    LedgerCommand,
    LedgerEntry,
    MissionGrant,
    StarterGrant,
    TreasuryScope,
)
from app.core.economy.policy import RewardPolicy, compensation_amount
from app.determinism import Clock

BERLIN = ZoneInfo("Europe/Berlin")


def _entry(row: RowMapping, scope: TreasuryScope) -> LedgerEntry:
    return LedgerEntry(
        id=row["id"],
        scope=scope,
        cause_type=Cause(row["cause_type"]),
        cause_id=row["cause_id"],
        idempotency_key=row["idempotency_key"],
        reward_policy_version=row["reward_policy_version"],
        amount=row["amount"],
        committed_at=row["committed_at"].astimezone(UTC),
        balance_after=row["balance_after"],
        contract_version=row["contract_version"],
    )


def balance(connection: Connection, scope: TreasuryScope) -> int:
    result: int | None = connection.execute(
        text("""
            SELECT balance_after FROM public.economy_entry
            WHERE family_id = :family_id AND kid_id = :kid_id ORDER BY id DESC LIMIT 1
        """),
        {"family_id": scope.family_id, "kid_id": scope.kid_id},
    ).scalar_one_or_none()
    return 0 if result is None else result


def _policy(connection: Connection, version: int) -> RewardPolicy:
    row = connection.execute(
        text("SELECT * FROM public.economy_policy WHERE version = :version"), {"version": version},
    ).mappings().one()
    return RewardPolicy(
        version=row["version"],
        starter_coins=row["starter_coins"],
        first_mission_coins=row["first_mission_coins"],
        later_mission_coins=row["later_mission_coins"],
        perfect_bonus_percent=row["perfect_bonus_percent"],
        one_mistake_bonus_percent=row["one_mistake_bonus_percent"],
        daily_mission_cap=row["daily_mission_cap"],
    )


def apply(
    connection: Connection,
    scope: TreasuryScope,
    command: LedgerCommand,
    request_key: str,
    clock: Clock,
) -> LedgerEntry:
    """Apply inside the caller's write transaction; the result is durable after commit."""
    if not 1 <= len(request_key) <= 255 or "\0" in request_key:
        raise ValueError("Invalid idempotency key.")
    policy_version = 1
    match command:
        case StarterGrant():
            cause_type, cause_id, basis = Cause.STARTER, scope.kid_id, ""
        case MissionGrant(mission_id, sequence, mistakes, material, side_minutes):
            cause_type, cause_id, basis = (
                Cause.MISSION_COMPLETE, mission_id, f"{sequence}:{mistakes}"
            )
            if side_minutes is not None:
                policy_version = 3
                basis = f"{basis}:side_{side_minutes}"
            elif material is not None:
                policy_version = 2
                basis = f"{basis}:{material}"
        case Compensation(remediation_id, requested_debit):
            cause_type, cause_id, basis = Cause.COMPENSATION, remediation_id, str(requested_debit)
    owner = {"family_id": scope.family_id, "kid_id": scope.kid_id}
    request = {**owner, "request_key": request_key}
    connection.execute(text("""
        INSERT INTO public.economy_treasury (family_id, kid_id)
        VALUES (:family_id, :kid_id) ON CONFLICT DO NOTHING
    """), owner)
    connection.execute(text("""
        SELECT kid_id FROM public.economy_treasury
        WHERE family_id = :family_id AND kid_id = :kid_id FOR UPDATE
    """), owner).scalar_one()

    keyed = connection.execute(text("""
        SELECT e.* FROM public.economy_request r JOIN public.economy_entry e ON e.id = r.entry_id
        WHERE r.family_id = :family_id AND r.kid_id = :kid_id AND r.request_key = :request_key
    """), request).mappings().one_or_none()
    if keyed is not None:
        if (keyed["cause_type"], keyed["cause_id"], keyed["basis"]) != (cause_type, cause_id, basis):
            raise IdempotencyConflict("Request key already belongs to different ledger input.")
        return _entry(keyed, scope)

    cause = {**owner, "cause_type": cause_type.value, "cause_id": cause_id}
    row = connection.execute(text("""
        SELECT * FROM public.economy_entry
        WHERE family_id = :family_id AND kid_id = :kid_id
            AND cause_type = :cause_type AND cause_id = :cause_id
    """), cause).mappings().one_or_none()
    if row is None:
        policy = _policy(connection, policy_version)
        instant = clock()
        if instant.utcoffset() is None:
            raise ValueError("Ledger clock must supply an aware instant.")
        day = instant.astimezone(BERLIN).date()
        current_balance = balance(connection, scope)
        match command:
            case StarterGrant():
                amount = policy.starter_coins
            case MissionGrant(_, sequence, mistakes, material, side_minutes):
                earned_today: int = connection.execute(text("""
                    SELECT COALESCE(SUM(amount), 0) FROM public.economy_entry
                    WHERE family_id = :family_id AND kid_id = :kid_id
                        AND cause_type = 'mission_complete' AND reward_day = :reward_day
                """), {**owner, "reward_day": day}).scalar_one()
                amount = policy.mission_reward(
                    sequence=sequence, mistakes=mistakes, earned_today=earned_today, material=material,
                    side_minutes=side_minutes,
                )
            case Compensation(_, requested_debit):
                amount = compensation_amount(requested_debit, current_balance)
        row = connection.execute(text("""
            INSERT INTO public.economy_entry (
                family_id, kid_id, cause_type, cause_id, basis, idempotency_key,
                reward_policy_version, amount, committed_at, reward_day, balance_after
            ) VALUES (
                :family_id, :kid_id, :cause_type, :cause_id, :basis, :idempotency_key,
                :version, :amount, :instant, :day, :balance
            ) RETURNING *
        """), {
            **cause, "basis": basis, "idempotency_key": f"{cause_type}:{cause_id}",
            "version": policy.version, "amount": amount, "instant": instant,
            "day": day, "balance": current_balance + amount,
        }).mappings().one()
    elif row["basis"] != basis:
        raise IdempotencyConflict("Ledger cause already belongs to different input.")
    connection.execute(text("""
        INSERT INTO public.economy_request (family_id, kid_id, request_key, entry_id)
        VALUES (:family_id, :kid_id, :request_key, :entry_id)
    """), {**request, "entry_id": row["id"]})
    return _entry(row, scope)
