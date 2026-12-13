from sqlalchemy import Engine

from app.core.economy.ledger import LedgerCommand, LedgerEntry, TreasuryScope
from app.determinism import Clock
from app.repositories import economy


class Treasury:
    """Server-side grant, compensation and committed balance boundary."""

    def __init__(self, engine: Engine, clock: Clock) -> None:
        self._engine = engine
        self._clock = clock

    def apply(self, scope: TreasuryScope, command: LedgerCommand, request_key: str) -> LedgerEntry:
        with self._engine.begin() as connection:
            entry = economy.apply(connection, scope, command, request_key, self._clock)
        return entry

    def balance(self, scope: TreasuryScope) -> int:
        with self._engine.connect() as connection:
            return economy.balance(connection, scope)
