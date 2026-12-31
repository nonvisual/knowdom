from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.core.economy.policy import PracticeMaterial
from app.core.practice import SideMinutes


class Cause(StrEnum):
    STARTER = "starter"
    MISSION_COMPLETE = "mission_complete"
    COMPENSATION = "compensation"
    PURCHASE = "purchase"


@dataclass(frozen=True)
class TreasuryScope:
    family_id: UUID
    kid_id: UUID


@dataclass(frozen=True)
class StarterGrant:
    # Historical writers and pre-upgrade fixtures use v1.
    policy_version: int = 1


@dataclass(frozen=True)
class MissionGrant:
    mission_id: UUID
    sequence: int
    mistakes: int
    material: PracticeMaterial | None = None
    side_minutes: SideMinutes | None = None


@dataclass(frozen=True)
class EmberGrant:
    mission_id: UUID
    material: PracticeMaterial | None = None


@dataclass(frozen=True)
class Compensation:
    remediation_id: UUID
    requested_debit: int


type LedgerCommand = StarterGrant | MissionGrant | EmberGrant | Compensation


@dataclass(frozen=True)
class LedgerEntry:
    id: int
    scope: TreasuryScope
    cause_type: Cause
    cause_id: UUID
    idempotency_key: str
    reward_policy_version: int
    amount: int
    committed_at: datetime
    balance_after: int
    contract_version: int


class IdempotencyConflict(ValueError):
    code = "idempotency_conflict"
