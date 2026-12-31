from uuid import UUID

from sqlalchemy import Connection, text

from app.core.economy.ledger import TreasuryScope
from app.valley_schema import SITE_IDS, NewSite, ValleyCommand, ValleySave


def _owner(scope: TreasuryScope) -> dict[str, UUID]:
    return {"family_id": scope.family_id, "kid_id": scope.kid_id}


def load(connection: Connection, scope: TreasuryScope) -> tuple[ValleySave, tuple[NewSite, ...]]:
    row = connection.execute(text("""
        SELECT valley, ARRAY(
            SELECT cause_id FROM public.economy_entry
            WHERE family_id = :family_id AND kid_id = :kid_id AND cause_type = 'purchase'
                AND basis IN ('ranger_lodge', 'lab', 'workshop')
        ) AS purchased
        FROM public.kids WHERE family_id = :family_id AND id = :kid_id
    """), _owner(scope)).one()
    purchased = set(row.purchased)
    state = ValleySave.model_validate(row.valley) if row.valley is not None else ValleySave()
    return state, tuple(site for site in NewSite if SITE_IDS[site] in purchased)


def prior(connection: Connection, scope: TreasuryScope, key: UUID) -> ValleyCommand | None:
    saved = connection.execute(text("""
        SELECT command FROM public.valley_request
        WHERE family_id = :family_id AND kid_id = :kid_id AND request_key = :key
    """), {**_owner(scope), "key": key}).scalar_one_or_none()
    return ValleyCommand.model_validate(saved) if saved is not None else None


def commit(
    connection: Connection, scope: TreasuryScope, state: ValleySave, command: ValleyCommand, key: UUID,
) -> None:
    connection.execute(text("""
        UPDATE public.kids SET valley = CAST(:valley AS jsonb) WHERE family_id = :family_id AND id = :kid_id
    """), {**_owner(scope), "valley": state.model_dump_json()})
    connection.execute(text("""
        INSERT INTO public.valley_request (family_id, kid_id, request_key, command)
        VALUES (:family_id, :kid_id, :key, CAST(:command AS jsonb))
    """), {**_owner(scope), "key": key, "command": command.model_dump_json()})
